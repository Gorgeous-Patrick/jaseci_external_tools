"""Ten source-only checks: pinned CLEAN runtime, no app run or DB."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'jaseci_external_tools'))
from deep_visit_suite.catalog import CATALOG
from deep_visit_suite.prepare import prepare_case
E=ROOT/'project-notes/measurements/ttg-deep-apps-20261202'
manifest=ROOT/'project-notes/measurements/ttg-recipe-no-setup-20261202/runtime-before/clean-manifest.json'
assert hashlib.sha256(manifest.read_bytes()).hexdigest()=='d4ca7e4396a384ed1847318ecc7ac7321058c3ab09e4fe366e6470312e7665ba'
env=dict(os.environ,TTG_RUNTIME_SOURCE=json.loads(manifest.read_text())['root'],TTG_PYTHON=str(ROOT/'reproduction/ttg-littlex-freethreaded/python.sh'),TTG_RUNTIME_CACHE=str(ROOT/'reproduction/ttg-background-batching-performance-20261117/cache-runtime-direct-runtime-v1-runtime'),TTG_CACHE_DIR=str(ROOT/'reproduction/ttg-background-batching-performance-20261117/cache-runtime-direct-runtime-v1-compiler'))
rows=[]
for app in CATALOG:
 prepared=prepare_case(app,'moderate',42,ROOT/'reproduction/ttg-deep-apps-20261202/compiler-cases-v2'/app)
 source=Path(prepared['source_dir'])/'server.jac'
 command=['bash',str(ROOT/'reproduction/ttg-continuation-performance/runtime.sh'),'-m','jaclang','check',str(source)]
 result=subprocess.run(command,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 log=E/('check-v2-'+app+'.log');log.write_text(result.stdout)
 row=dict(app=app,command=command,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),exit_code=result.returncode,log=str(log))
 rows.append(row);print(json.dumps(row),flush=True)
receipt=dict(passed=all(r['exit_code']==0 for r in rows),checks=rows,environment={k:env[k]for k in ('TTG_RUNTIME_SOURCE','TTG_PYTHON','TTG_RUNTIME_CACHE','TTG_CACHE_DIR')},runtime_manifest=dict(path=str(manifest),sha256=hashlib.sha256(manifest.read_bytes()).hexdigest()),DB_connections=0,native_execution=False)
(E/'check-v2.json').write_text(json.dumps(receipt,indent=2)+'\n')
raise SystemExit(0 if receipt['passed']else 1)
