import json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'jaseci_external_tools'))
parent=json.loads(Path('/run/user/1007/ttg-complete-missing36-plan-20261207-ready-v4/plan.json').read_text())
out=Path(sys.argv[1]);out.mkdir(mode=0o700)
env=dict(os.environ);env.update(parent['environment']);env.update(TTG_RUNTIME_SOURCE=str(ROOT/'jac-ttg'),TTG_RUNTIME_CACHE=str(out/'runtime-cache'),TTG_CACHE_DIR=str(out/'compiler-cache'),TMPDIR=str(out))
rows=[]
for app in ('erpnext_cost_rollup','openfga_check'):
 module=__import__('conditional_business_suite.'+app+'.prepare',fromlist=['adapter']);adapter=module.adapter()
 raw=adapter.prepare_case(app,'larger',42,out/app)
 cmd=parent['launch_argv']+[str(ROOT/'reproduction/ttg-complete-experiment-20261207/catalog.py'),'--source',str(out/app/'server.jac'),'--output',str(out/(app+'-catalog.json')),'--walker',raw['operations'][0]['walker']]
 with (out/(app+'.log')).open('w') as f:r=subprocess.run(cmd,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=300)
 rows.append(dict(app=app,exit_code=r.returncode));print(json.dumps(rows[-1]),flush=True)
 if r.returncode:print((out/(app+'.log')).read_text()[-10000:]);break
(out/'result.json').write_text(json.dumps(rows,indent=2))
assert len(rows)==2 and all(r['exit_code']==0 for r in rows)
