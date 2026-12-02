import json,os,subprocess
from pathlib import Path
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1];E=ROOT/'project-notes/measurements'/OWN.name
p=json.loads((E/'plan.json').read_text());runtime=json.loads(Path(p['runtimes']['conservative']['overlay']['path']).read_text())['root']
env={**os.environ,'TTG_PYTHON':str(ROOT/'reproduction/ttg-littlex-freethreaded/python.sh'),'TTG_RUNTIME_SOURCE':runtime,'TTG_RUNTIME_CACHE':p['cache']['runtime'],'TTG_CACHE_DIR':p['cache']['compiler'],'TTG_RECIPE_OBSERVER':p['observer']['path']}
for mode in ['stages','heavy']:
 r=subprocess.run(['bash',str(ROOT/'reproduction/ttg-continuation-performance/runtime.sh'),str(OWN/'bootstrap.py'),mode],env=env,capture_output=True,text=True)
 (E/f'bootstrap-{mode}-v2.log').write_text(r.stdout+r.stderr);print(mode,r.returncode,r.stdout[-1600:],r.stderr[-600:]);assert r.returncode==0 and 'Traceback'not in r.stderr
