# RLT-ARENA-001A — A0-002 generation-only handoff
2026-12-28. Candidate prepared for an independent operator, not an accepted execution. Parent intake: f9a81f5c2d6528ef81991ccf8be1c7a3a0031b65. Phase 0 and A0-001 remain unchanged. No benchmark/checker build, checker run, performance run, or Doppio proof replay. A0 remains BLOCKED regardless of the generation result until dependency and independent acceptance review.

## Scope and fixed controls
The sealed roster is 312 cases: 138 tutorial, 169 renovation, 5 standalone corner cases. The two multi-case generators independently enumerate the 307 published expansion names/outcome buckets (one missing renovation either case is included), and the five single generators recover the rest. Of 312, six are previously unavailable, 306 are already frozen. Compare every actual name, outcome, size and SHA-256 against the preregistered release metadata; extra/missing/changed/duplicate cases are not success. No rerun replaces an earlier attempt. No evaluation of theorem correctness or engine performance follows. The upstream Lean compiler/exporter used for generating test data may check declarations or deliberately construct invalid data internally: this is the registered data-generation step, not an Arena checker run.

The source and previous intake evidence are bound by exact SHA-256; source archive is extracted with path/type checks, with no upstream code executed outside the sandbox. Use the official pinned Lean Linux x86-64 release archive only (684,798,466 bytes; digest c16c21c370fc7a2ac176bf63413354be151503eaa39f3d888bdd39472a92054c). No floating toolchain or automatic package installation. The tutorial and renovation have empty Lake package lists. Each job receives a fresh copied source directory, uses the reviewed pinned recipes and records its logs; bundled leanexport used, no external exporter fallback. External network download of the release precedes execution, and actual generation is behind bwrap network namespace and home/session isolation probes. The source, toolchain and outputs are still untrusted code/data; isolation is not a hardened containment proof, and address-space/file CPU/time limits are per-process/command, not a global memory or disk quota. Use a disposable Linux machine or reviewed isolated VPS with no unrelated work or credentials exposed. A fail-closed preflight is mandatory. No sudo or sysctl changes. Require at least 30 GiB free initially, 20 GiB reserve, 8 GiB available RAM and two cores. The script never deletes a work directory. A fresh work path is required; failure after work creation preserves staged files and emits sealed evidence where possible. If failure occurs before creating the work directory, return the preflight output.

## Run
Prerequisites: x86-64 Linux ordinary user, Python 3.10+, bubblewrap, GNU timeout/tar, zstd, curl, SHA256 tools. Review this candidate and verify its manifest before running. Download or copy the existing **RLT-ARENA-001A-A0-intake-001.tar.gz** to the VPS. Its exact SHA-256 must be f5c9c49e52b0fd8759a26fceefa40d9d8349fdeac7427a10b7045684f493828f. This is the prior intake snapshot; do not redownload the mutable website as a substitute.

From the A0-002 directory:
```bash
sha256sum -c SHA256SUMS
python3 -I -B a0_generate.py --selftest
python3 -I -B a0_generate.py --preflight
```
Stop if any fails. Only if the operator approves this generator-only run and the isolation/resource conditions are met:
```bash
W="$HOME/rlt-arena-a0-002-$(date -u +%Y%m%dT%H%M%SZ)"
python3 -I -B a0_generate.py --run \
  --evidence "$HOME/RLT-ARENA-001A-A0-intake-001.tar.gz" \
  --work "$W"
```
Optional --toolchain-archive points to an already acquired exact release file; otherwise curl acquires the pinned archive. Return the printed result, archive and manifest SHA-256 and **RLT-ARENA-001A-A0-002-evidence.tar.gz** under W. Successful generation requires 312 MATCH, 0 MISSING/MISMATCH/EXTRA; it does not grant A0 acceptance. Failure exit 3; preserve any output. Do not remove work until the received archive is inspected. Estimated resource needs are planning bounds, not a measured full run.

## Separate dependency intake
LOCK-INTAKE.json records 27 verified lock/toolchain files, with original pinned external source, Git blob SHA-1 and computed SHA-256. They were retrieved read-only and matched prior pinned tree metadata; locks/ holds exact contents. LOCK-REFERENCES.json lists direct lock-declared Lake/Cargo dependencies and toolchain selectors; it does not establish transitive source closure. In particular, resolve and hash all required toolchain release artifacts, Lake Git repos and nested manifests, Cargo registry/git package bytes and checksums, platform/compiler/runtime dependencies, build-script dynamic fetches and compiler environment. Need review of con-leche v4.37.0 and soulgem v4.38.0-rc2 release/toolchain assets, Rust/Cargo/LLVM pinned configuration and build scripts for sokonanoda and leap, original offline build closure, and explicit evidence of inputs/executables for historical runs. No package retrieval/build beyond 27 lock file observations was attempted here. Do not infer complete dependency closure or identical run identity from lock declaration/source equality. Doppio executable verified during A0-001, theorem proof replay separate. A0 remains blocked.

## Developer validation
11 local comparator/path controls passed (exact, missing, changed label/size/hash, extra, duplicate, four path rejections); source extraction verified A0 archive hash and 312-case roster, recovered all 553 source files. Local actual isolation probe failed with NETLINK_ROUTE operation not permitted; preflight also refused free disk below 30 GiB. No real toolchain download or generation executed by the developer, so command compatibility, resource figures and end-to-end outputs await the VPS run. No new result is RLT-RV-admitted.
