#!/usr/bin/env python3
"""Read-only intake: no extraction, no invocation of upstream code."""
import collections, hashlib, json, pathlib, re, tarfile, yaml
BASE=pathlib.Path(__file__).resolve().parent
RAW=BASE/'raw'; REG=BASE/'registered'; GEN=BASE/'derived'; GEN.mkdir(exist_ok=True)
PIN='e0ebad7605c60fb0e98ad1a9e5e27d8d610ddc17'
def read(p): return json.loads(p.read_text())
def dump(name,v): (GEN/name).write_text(json.dumps(v,sort_keys=True,indent=2,ensure_ascii=False)+'\n')
def sha(data):return hashlib.sha256(data).hexdigest()
def safe(n):
 p=pathlib.PurePosixPath(n)
 return bool(n) and not p.is_absolute() and '..' not in p.parts and p.as_posix()==n and '\\' not in n
def tarfiles(path,strip_root=False):
 files={}; root=None; total=0
 with tarfile.open(path,'r:gz') as t:
  for m in t:
   if not safe(m.name):raise ValueError('unsafe path '+m.name)
   if m.isdir():
    if strip_root and root is None:root=m.name
    continue
   if not m.isreg() or m.size>50_000_000:raise ValueError('unsafe member '+m.name)
   name=m.name
   if strip_root:
    if root is None or not name.startswith(root+'/'):raise ValueError('bad source archive root')
    name=name[len(root)+1:]
   if name in files:raise ValueError('duplicate file '+name)
   if not safe(name):raise ValueError('unsafe stripped path')
   total+=m.size
   if total>1_000_000_000:raise ValueError('size budget exceeded')
   data=t.extractfile(m).read()
   if len(data)!=m.size:raise ValueError('size mismatch')
   files[name]=data
 return files
src=tarfiles(RAW/'arena-source.tar.gz',True)
tree=read(RAW/'git-tree.json'); blobs={x['path']:x for x in tree if x['type']=='blob'}
assert len(blobs)==sum(x['type']=='blob' for x in tree)
assert set(src)==set(blobs),(set(src)-set(blobs),set(blobs)-set(src))
for path,data in src.items():
 obj=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
 assert obj==blobs[path]['sha'] and len(data)==blobs[path]['size'],path
reg=read(REG/'registration.json'); inv=read(REG/'SOURCE-ROSTER.json')
assert reg['arena']['commit']==PIN==inv['arena_commit']
for row in inv['files']:
 assert row['git_blob_sha1']==blobs[row['path']]['sha'] and row['size']==blobs[row['path']]['size'],row
def config_hash(path,kind,config):
 paths=[path]
 if 'dir' in config: paths.append(('checkers/' if kind=='checkers' else '')+config['dir'])
 for key in ('file','leanfile'):
  if key in config:paths.append(config[key])
 if 'leanfile' in config:paths.append('tests/lean-toolchain')
 if kind=='checkers':paths.append('flake.lock')
 names=sorted(x for x in src if any(x==p or x.startswith(p.rstrip('/')+'/') for p in paths))
 h=hashlib.sha256()
 version=f'{kind} results v3'+(' export v1' if kind=='tests' else '')
 for n,d in [('versions',version.encode())]+[(k,src[k]) for k in names]:
  for part in (n.encode(),d):h.update(len(part).to_bytes(8,'big'));h.update(part)
 return h.hexdigest()[:16]
tc={k:yaml.safe_load(v) for k,v in src.items() if k.startswith('tests/') and k.endswith('.yaml')}
cc={k:yaml.safe_load(v) for k,v in src.items() if k.startswith('checkers/') and k.endswith('.yaml')}
th={p:config_hash(p,'tests',c) for p,c in tc.items()}
ch={p[9:-5]:config_hash(p,'checkers',c) for p,c in cc.items()}
assert len(tc)==209 and len(cc)==42
r=read(RAW/'results.json'); assert r['meta']['git_revision']==PIN and r['meta']['github_run_id']=='52335685400'
assert len({x['name'] for x in r['tests']})==len(r['tests'])
assert {x['yaml_file'] for x in r['tests']}==set(tc)
assert {x['name'] for x in r['checkers']}==set(ch)
checkers={x['name']:x for x in r['checkers']}
# Compare actual config fields, except declines (expanded by Arena), and publication metadata.
checker_fields=[]
for p,c in sorted(cc.items()):
 name=p[9:-5]
 for k,v in c.items():
  if k=='declines':continue
  assert checkers[name].get(k)==v,(name,k)
 checker_fields.append(name)
tests={x['name']:x for x in r['tests']}
input_files=tarfiles(RAW/'lean-arena-tests.tar.gz')
roster=[]; mismatch=[]
for name,t in sorted(tests.items()):
 p=t['yaml_file']; cfg=tc[p]; base=p.removeprefix('tests/').removesuffix('.yaml')
 assert name==base or (cfg.get('multiple') and name.startswith(base+'/')),(name,p)
 known_outcome=cfg.get('outcome')
 if known_outcome is not None: assert t['outcome']==known_outcome,(name,known_outcome,t['outcome'])
 size=t['size']; digest=t['sha256']; assert type(size)==int and size>=0 and re.fullmatch(r'[a-f0-9]{64}',digest)
 ar=('good' if t['outcome']=='accept' else 'bad')+'/'+name+'.ndjson' if t['outcome'] in ('accept','reject') else None
 classification='LARGE_DEFERRED' if size>10485760 else 'MISSING_GENERATED_BYTES'
 source=None; data=None
 if ar in input_files:
  data=input_files.pop(ar); source='arena_test_archive:'+ar; classification='LOCKED_ARCHIVE'
 elif 'file' in cfg:
  data=src[cfg['file']]; source='pinned_source:'+cfg['file'];classification='LOCKED_SOURCE'
 if data is not None:
  if len(data)!=size or sha(data)!=digest:mismatch.append(name)
 roster.append(dict(name=name,yaml_file=p,expected=t['outcome'],expected_provenance='source_yaml' if known_outcome else 'published_expansion_metadata_requires_independent_generator_review',size=size,sha256=digest,lean4export_version=t.get('lean4export_version'),lean_version=t.get('lean_version'),lean_githash=t.get('lean_githash'),source_hash16=th[p],status=classification,byte_location=source,bytes_verified=data is not None and len(data)==size and sha(data)==digest))
assert not input_files,list(input_files)
assert not mismatch,mismatch
cells={}
for x in r['results']:
 key=x['checker'],x['test']; assert key not in cells,key
 assert key[0] in checkers and key[1] in tests,key
 cells[key]=x
assert len(cells)==len(checkers)*len(tests)
cohort=[x['id'] for x in reg['checker_roster']]
record=[]; source_mismatch=[]
for c in cohort:
 for t in roster:
  x=cells[c,t['name']]
  same=x.get('test_hash')==t['source_hash16'] and x.get('checker_hash')==ch[c]
  if not same:source_mismatch.append([c,t['name'],x.get('checker_hash'),x.get('test_hash')])
  record.append({k:x.get(k) for k in ['checker','test','status','correctness','exit_code','date','github_run_id','github_run_url','github_job_url','checker_hash','test_hash','instructions','cpu_time','wall_time','max_rss']} | {'source_hash_match':same,'input_bytes_available':t['bytes_verified'],'exact_original_execution_identity':'UNATTESTED'})
dump('expanded-roster.json',roster);dump('cohort-cells.json',record)
dump('source-hashes.json',{'checkers':ch,'test_definitions':th})
summary={'source_blobs_verified':len(src),'registered_source_entries_verified':len(inv['files']),'test_definitions':len(tc),'checker_definitions':len(cc),'checker_config_field_matches':len(checker_fields),'expanded_tests':len(tests),'published_cells':len(cells),'cohort_cells':len(record),'cohort_source_hash_mismatches':source_mismatch,'disposition':dict(collections.Counter(x['status'] for x in roster)),'expected':dict(collections.Counter(x['expected'] for x in roster)),'small_expected':dict(collections.Counter(x['expected'] for x in roster if x['size']<=10485760)),'label_source':dict(collections.Counter(x['expected_provenance'] for x in roster)),'locked_bytes':sum(x['size'] for x in roster if x['bytes_verified']),'missing':[x for x in roster if x['status']=='MISSING_GENERATED_BYTES'],'large':[x for x in roster if x['status']=='LARGE_DEFERRED'],'cohort_published_status':{c:dict(collections.Counter(x['status'] for x in record if x['checker']==c)) for c in cohort},'cohort_run_ids':{c:sorted(set(str(x['github_run_id']) for x in record if x['checker']==c)) for c in cohort}}
dump('summary.json',summary);print(json.dumps(summary,indent=2))
# Read source pins, never execute recipes.
dump('external-source-roots.json',{'tests':{p:{k:v for k,v in c.items() if k in ['url','ref','rev','module','run','pre-build']} for p,c in tc.items() if 'url' in c},'checkers':{p:{k:v for k,v in c.items() if k in ['url','ref','rev','build','run','threads']} for p,c in cc.items() if p[9:-5] in cohort},'local_toolchains':{p:src[p].decode().strip() for p in src if p.endswith('lean-toolchain')},'flake_lock':json.loads(src['flake.lock'])})
