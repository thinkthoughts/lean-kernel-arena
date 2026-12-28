#!/usr/bin/env python3
"""A0-002 generation-only runner. No Arena checker invocation."""
import argparse, hashlib, json, os, pathlib, platform, re, shutil, stat, subprocess, sys, tarfile, time
P=pathlib.Path
GIB=1024**3
A0_SHA="f5c9c49e52b0fd8759a26fceefa40d9d8349fdeac7427a10b7045684f493828f"
SOURCE_SHA="f2240b827b8c00a8d10fd9f79b9ad27be9710159ad6d600ec7ee47f6f676f876"
LEAN_SHA="c16c21c370fc7a2ac176bf63413354be151503eaa39f3d888bdd39472a92054c"
LEAN_SIZE=684798466
LEAN_URL="https://github.com/leanprover/lean4/releases/download/v4.38.0-rc1/lean-4.38.0-rc1-linux.tar.zst"
ROSTER=P(__file__).resolve().with_name("GENERATION-ROSTER.json")
SINGLES=[
 ("nested-arg-under-var-head","tutorial","CornerCases.NestedArgUnderVarHead",["T"]),
 ("nested-nonuniform-param","tutorial","CornerCases.NestedNonuniformParam",["E"]),
 ("nested-duplicate-aux",None,"Test",["mdNestDuplicateAux"]),
 ("nested-redex-aux",None,"Test",["nestedRedex"]),
 ("vanishing-occurrence",None,"Test",["VanishPos","VanishNeg"]),
]
def sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
 return h.hexdigest()
def require(ok,msg):
 if not ok: raise RuntimeError(msg)
def dump(p,v): p.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n",encoding="utf-8")
def safe_name(n):
 p=pathlib.PurePosixPath(n)
 return bool(n) and not p.is_absolute() and ".." not in p.parts and p.as_posix()==n and "\\" not in n
def safe_file(p,root):
 return p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root.resolve()) and all(not x.is_symlink() for x in [p,*p.parents] if x!=root and x.is_relative_to(root))
def free(p):return shutil.disk_usage(p).free
def mem():
 return int(next(x.split()[1] for x in P("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable:")))*1024
def base_bwrap():
 v=["bwrap","--unshare-all","--die-with-parent","--new-session","--cap-drop","ALL","--clearenv"]
 for x in ("/usr","/bin","/lib","/lib64"):
  if P(x).exists():v+=["--ro-bind",x,x]
 if P("/etc/ld.so.cache").exists():v+=["--ro-bind","/etc/ld.so.cache","/etc/ld.so.cache"]
 return v+["--proc","/proc","--dev","/dev","--tmpfs","/tmp","--setenv","HOME","/tmp","--setenv","PATH","/lean/bin:/usr/bin:/bin","--setenv","LC_ALL","C.UTF-8","--setenv","TZ","UTC","--setenv","LEAN_NUM_THREADS","2","--setenv","LEAN_ABORT_ON_PANIC","1"]
def preflight(base,required_disk=30*GIB):
 require(os.geteuid()!=0,"run as ordinary user, never root")
 require(platform.system()=="Linux" and platform.machine()=="x86_64","Linux x86_64 required")
 for c in ("bwrap","timeout","tar","zstd","curl"):
  require(shutil.which(c) is not None,"missing "+c)
 require(free(base)>=required_disk,"insufficient free disk (30 GiB initial; 20 GiB reserve)")
 require(mem()>=8*GIB and (os.cpu_count() or 0)>=2,"need >=8 GiB available RAM and >=2 logical CPUs")
 # Verify separate network namespace and no host HOME mount; run harmless system program only.
 old=os.readlink("/proc/self/ns/net")
 q=subprocess.run(["timeout","20s"]+base_bwrap()+["--","/usr/bin/readlink","/proc/self/ns/net"],capture_output=True,text=True,timeout=25)
 require(q.returncode==0 and q.stdout.strip().startswith("net:[") and q.stdout.strip()!=old,"network isolation probe failed: "+q.stderr.strip()[:400])
 q=subprocess.run(["timeout","20s"]+base_bwrap()+["--","/bin/bash","-c",'test "$HOME" = /tmp && test ! -e /home && test ! -e /root && test ! -e /run/user'],capture_output=True,timeout=25)
 require(q.returncode==0,"host home/session containment probe failed")
 return {"isolation":"network namespace distinct; home/session paths absent","disk_free_bytes":free(base),"memory_available_bytes":mem(),"cpu_count":os.cpu_count(),"kernel":platform.release(),"python":platform.python_version()}
def limited(cmd):
 return ["/bin/bash","-c",'ulimit -v 12582912; ulimit -f 1048576; ulimit -c 0; exec "$@"',"bounded"]+cmd
def sandbox(job,lean,cmd,log,stdout=None,timeout=900,out=False,src=True):
 require(free(job)>=20*GIB,"disk reserve breached")
 args=["timeout","--kill-after=10s",str(timeout)+"s"]+base_bwrap()+["--bind",str(job),"/work"]
 if lean:args+=["--ro-bind",str(lean),"/lean"]
 if out:args+=["--setenv","OUT","/work/out"]
 args+=["--chdir","/work/src" if src else "/work","--"]+limited(cmd)
 with log.open("xb") as err:
  if stdout:
   with stdout.open("xb") as outp:q=subprocess.run(args,stdout=outp,stderr=err)
  else:q=subprocess.run(args,stdout=err,stderr=subprocess.STDOUT)
 require(q.returncode==0,f"isolated command failed ({q.returncode}); see {log.name}")
def unpack_source(a0,dest):
 require(sha(a0)==A0_SHA,"A0 evidence archive digest mismatch")
 with tarfile.open(a0,"r:gz") as t: 
  m=t.getmember("raw/arena-source.tar.gz")
  require(m.isreg() and m.size<10*1024**2,"bad source member")
  source=t.extractfile(m).read()
  r=json.load(t.extractfile("derived/expanded-roster.json"))
 require(hashlib.sha256(source).hexdigest()==SOURCE_SHA,"source archive digest mismatch")
 # Read only from the hash-pinned source archive; no links or special files.
 import io
 dest.mkdir()
 seen=set(); total=0
 with tarfile.open(fileobj=io.BytesIO(source),mode="r:gz") as t:
  for m in t:
   require(safe_name(m.name),"unsafe source member")
   parts=pathlib.PurePosixPath(m.name).parts
   require(parts[0]=="leanprover-lean-kernel-arena-e0ebad7","unexpected source root")
   if m.isdir():continue
   require(len(parts)>1 and m.isreg() and m.name not in seen,"bad source member")
   seen.add(m.name); total+=m.size; require(total<50*1024**2,"source unpack limit")
   target=dest.joinpath(*parts[1:]);target.parent.mkdir(parents=True,exist_ok=True)
   with target.open("xb") as f:shutil.copyfileobj(t.extractfile(m),f)
 expect=[{k:x[k] for k in ("name","expected","size","sha256","status","yaml_file")} for x in r if x["expected_provenance"].startswith("published_expansion") or x["status"]=="MISSING_GENERATED_BYTES"]
 require(expect==json.loads(ROSTER.read_text()),"sealed generation roster mismatch")
def validate(expected,observed):
 by={}
 for x in observed:
  require(x["name"] not in by,"duplicate observed "+x["name"])
  by[x["name"]]=x
 require(len({x["name"] for x in expected})==len(expected),"duplicate expected")
 rows=[]
 for e in expected:
  o=by.pop(e["name"],None)
  status="MISSING" if o is None else ("MATCH" if all(o[k]==e[k] for k in ("expected","size","sha256")) else "MISMATCH")
  rows.append({"name":e["name"],"status":status,"registered":e,"observed":o})
 rows.extend({"name":k,"status":"EXTRA","observed":v} for k,v in sorted(by.items()))
 return rows
def collect(job,group,evidence,observed):
 for label,outcome in (("good","accept"),("bad","reject"),("either","either")):
  d=job/"out"/label
  if not d.exists():continue
  require(d.is_dir() and not d.is_symlink() and d.resolve().is_relative_to(job.resolve()),"bad output directory")
  for p in sorted(d.iterdir()):
   if p.name.endswith(".info.json"):continue
   require(p.suffix==".ndjson" and safe_file(p,job),"unexpected output: "+p.name)
   name=group+"/"+p.stem
   require(re.fullmatch(r"[A-Za-z0-9_.-]+",p.stem) is not None,"unsafe case name")
   dest=evidence/"generated"/group/label/p.name;dest.parent.mkdir(parents=True,exist_ok=True)
   require(not dest.exists(),"duplicate destination")
   require(p.stat().st_size<=10485760,"output greater than registered small-input limit")
   shutil.copyfile(p,dest)
   observed.append({"name":name,"expected":outcome,"size":dest.stat().st_size,"sha256":sha(dest),"file":dest.relative_to(evidence).as_posix()})
def selftest():
 expected=[{"name":"x","expected":"either","size":1,"sha256":"a"}]
 assert validate(expected,expected)[0]["status"]=="MATCH"
 assert validate(expected,[])[0]["status"]=="MISSING"
 for key,value in (("expected","reject"),("size",2),("sha256","b")):
  assert validate(expected,[expected[0]|{key:value}])[0]["status"]=="MISMATCH"
 assert validate(expected,expected+[expected[0]|{"name":"y"}])[-1]["status"]=="EXTRA"
 try: validate(expected,expected+expected)
 except RuntimeError:pass
 else:raise RuntimeError("duplicate escaped")
 for n in ("/absolute","../escape","a/../escape","a\\escape"):assert not safe_name(n)
 print("selftest: 11/11 checks; no upstream code")
def main():
 ap=argparse.ArgumentParser();mode=ap.add_mutually_exclusive_group(required=True);mode.add_argument("--preflight",action="store_true");mode.add_argument("--selftest",action="store_true");mode.add_argument("--run",action="store_true")
 ap.add_argument("--evidence",type=P);ap.add_argument("--work",type=P);ap.add_argument("--toolchain-archive",type=P)
 a=ap.parse_args()
 if a.selftest:selftest();return 0
 if a.preflight:
  print(json.dumps(preflight(P.home()),indent=2));return 0
 require(a.evidence and a.work,"--run needs --evidence and a fresh --work")
 a0=a.evidence.resolve();work=a.work.resolve()
 require(work.parent.is_dir() and not work.exists(),"work directory must be new; no cleanup/reuse")
 info=preflight(work.parent)
 os.umask(0o077);work.mkdir();ev=work/"evidence";ev.mkdir();logs=ev/"logs";logs.mkdir();dump(ev/"preflight.json",info)
 expected=json.loads(ROSTER.read_text());observed=[];fail=None;start=time.time()
 try:
  source=work/"source";unpack_source(a0,source)
  setup=work/"toolchain-intake";setup.mkdir();archive=setup/"lean.tar.zst"
  if a.toolchain_archive:shutil.copyfile(a.toolchain_archive.resolve(),archive)
  else:
   with (logs/"download.log").open("xb") as f:
    q=subprocess.run(["curl","--fail","--location","--silent","--show-error","--proto","=https","--proto-redir","=https","--max-time","1800","--max-filesize","800000000",LEAN_URL,"-o",str(archive)],stdout=f,stderr=f)
   require(q.returncode==0,"toolchain download failed")
  require(archive.stat().st_size==LEAN_SIZE and sha(archive)==LEAN_SHA,"Lean archive identity mismatch")
  sandbox(setup,None,["tar","--zstd","--no-same-owner","--no-same-permissions","-xf","/work/lean.tar.zst"],logs/"unpack.log",timeout=600,src=False)
  roots=[p for p in setup.iterdir() if p.is_dir() and not p.is_symlink()]
  require(len(roots)==1,"unexpected toolchain archive layout")
  lean=roots[0];ids={}
  for n in ("lean","lake","leanexport"):
   p=lean/"bin"/n;require(p.is_file() and p.resolve().is_relative_to(lean.resolve()),"toolchain binary absent/outside: "+n);ids[n]=sha(p)
  dump(ev/"toolchain.json",{"archive_sha256":LEAN_SHA,"archive_size":LEAN_SIZE,"binaries":ids,"version_pin":"v4.38.0-rc1"})
  # Every job gets a fresh source copy. Commands mirror pinned lka.py recipes, not lka.py itself.
  for group in ("tutorial","renovation"):
   job=work/("multi-"+group);job.mkdir();shutil.copytree(source/group,job/"src");(job/"out").mkdir()
   module=group.capitalize()
   sandbox(job,lean,["lake","build",module+".Meta"],logs/(group+"-build.log"))
   sandbox(job,lean,["lake","env","lean",module+".lean"],logs/(group+"-generate.log"),out=True,timeout=1800)
   collect(job,group,ev,observed)
  for name,project,module,decls in SINGLES:
   job=work/("single-"+name);job.mkdir();d=job/"src"
   if project:shutil.copytree(source/project,d)
   else:
    d.mkdir();shutil.copyfile(source/"tests"/"corner-cases"/(name+".lean"),d/"Test.lean")
    shutil.copyfile(source/"tests"/"lean-toolchain",d/"lean-toolchain")
    (d/"lakefile.toml").write_text('name = "test"\n\n[[lean_lib]]\nname = "Test"')
   sandbox(job,lean,["lake","build",module],logs/(name+"-build.log"))
   dest=ev/"generated"/"corner-cases"/(name+".ndjson");dest.parent.mkdir(parents=True,exist_ok=True)
   sandbox(job,lean,["lake","env","/lean/bin/leanexport",module,"--",*decls],logs/(name+"-export.log"),stdout=dest)
   require(dest.stat().st_size<=10485760,"output too large")
   observed.append({"name":"corner-cases/"+name,"expected":"either","size":dest.stat().st_size,"sha256":sha(dest),"file":dest.relative_to(ev).as_posix()})
  require(all(sha(lean/"bin"/n)==h for n,h in ids.items()),"toolchain identity changed")
 except Exception as e:fail=str(e)
 try: rows=validate(expected,observed)
 except Exception as e:
  fail=(fail+"; " if fail else "")+str(e)
  rows=[{"name":x["name"],"status":"MISSING","registered":x} for x in expected]
 dump(ev/"observed.json",observed);dump(ev/"comparison.json",rows)
 counts={k:sum(x["status"]==k for x in rows) for k in ("MATCH","MISSING","MISMATCH","EXTRA")}
 outcome="GENERATION_MATCH" if not fail and counts=={"MATCH":312,"MISSING":0,"MISMATCH":0,"EXTRA":0} else "BLOCKED_OR_DEVIATION"
 dump(ev/"STATUS.json",{"generation":outcome,"A0":"BLOCKED_PENDING_DEPENDENCY_AND_INDEPENDENT_REVIEW","checker_runs":0,"elapsed_seconds":round(time.time()-start,1),"counts":counts,"failure":fail,"a0_input_sha256":A0_SHA,"source_sha256":SOURCE_SHA,"runner_sha256":sha(P(__file__).resolve()),"roster_sha256":sha(ROSTER)})
 manifest=ev/"MANIFEST.sha256"
 with manifest.open("x") as f:
  for p in sorted(ev.rglob("*")):
   if p!=manifest and p.is_file():
    require(safe_file(p,ev),"unsafe evidence member")
    f.write(sha(p)+"  "+p.relative_to(ev).as_posix()+"\n")
 bundle=work/"RLT-ARENA-001A-A0-002-evidence.tar.gz"
 with tarfile.open(bundle,"x:gz") as t:t.add(ev,arcname="evidence",recursive=True)
 print(json.dumps({"generation":outcome,"counts":counts,"A0":"BLOCKED","evidence":str(bundle),"archive_sha256":sha(bundle),"manifest_sha256":sha(manifest),"failure":fail},indent=2))
 return 0 if outcome=="GENERATION_MATCH" else 3
if __name__=="__main__":
 try:sys.exit(main())
 except Exception as e:print("STOP:",e,file=sys.stderr);sys.exit(3)
