"""TPC-H syntax on the experiment's exact frozen CLEAN source; no DB."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path('/home/baichuan/jaseci')
E = ROOT / 'project-notes/measurements/ttg-deep-tpch-20261202'
manifest = ROOT / 'project-notes/measurements/ttg-recipe-no-setup-20261202/runtime-before/clean-manifest.json'
assert hashlib.sha256(manifest.read_bytes()).hexdigest() == 'd4ca7e4396a384ed1847318ecc7ac7321058c3ab09e4fe366e6470312e7665ba'
env = dict(os.environ,
    TTG_RUNTIME_SOURCE=json.loads(manifest.read_text())['root'],
    TTG_PYTHON=str(ROOT / 'reproduction/ttg-littlex-freethreaded/python.sh'),
    TTG_RUNTIME_CACHE=str(ROOT / 'reproduction/ttg-background-batching-performance-20261117/cache-runtime-direct-runtime-v1-runtime'),
    TTG_CACHE_DIR=str(ROOT / 'reproduction/ttg-background-batching-performance-20261117/cache-runtime-direct-runtime-v1-compiler'))
source = ROOT / 'jaseci_external_tools/deep_visit_tpch/app/server.jac'
argv = ['bash', str(ROOT / 'reproduction/ttg-continuation-performance/runtime.sh'), '-m', 'jaclang', 'check', str(source)]
completed = subprocess.run(argv, env=env, capture_output=True, text=True)
log = E / 'source-check-frozen-v1.log'
log.write_text(completed.stdout + completed.stderr)
receipt = dict(passed=completed.returncode == 0, exit_code=completed.returncode,
               runtime_manifest=str(manifest), runtime_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
               command=argv, log=str(log), log_sha256=hashlib.sha256(log.read_bytes()).hexdigest(),
               scope='DB-free source check; native acceptance pending', DB_connections=0)
(E / 'source-check-frozen-v1.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt), flush=True)
raise SystemExit(completed.returncode)
