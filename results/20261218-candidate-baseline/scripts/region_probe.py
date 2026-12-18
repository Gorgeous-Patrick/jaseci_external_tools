"""Replay only compilation on the saved sources. No application or DB launch."""
import os, sys, json, hashlib, tempfile, subprocess
from pathlib import Path
E=Path(__file__).resolve().parents[2]/'project-notes/measurements/visitweave-candidate-perf-20261218'
if len(sys.argv)==1:
    v=json.loads((E/'dbtime.json').read_text())
    with tempfile.TemporaryDirectory(prefix='vw-region-') as tmp:
        env={**os.environ,**v['environment'],'TTG_RUNTIME_CACHE':tmp+'/runtime','TTG_CACHE_DIR':tmp+'/compiler','TMPDIR':tmp}
        subprocess.run(v['launch_argv']+[str(Path(__file__).resolve()),'inside'],env=env,check=True,timeout=90)
    sys.exit()
from jaclang.compiler.driver.program import JacProgram
from jaclang.compiler.frontend import unitree as u
from jaclang.runtime.ttg_dependencies import compile_checkpoint_plan
from jaclang.runtime import ttg_visit_dependencies as vd
from jaclang.runtime import ttg_recursive_calls as rc
from jaclang.runtime.ttg_access_graph import text
def inspect_arch(arch,record):
    errors=[]
    def capture(f,event,val):
        if event=='exception' and f.f_code.co_name=='fail':
            frames=[]
            frame=f.f_back
            while frame and frame.f_code.co_filename==f.f_code.co_filename:
                local=frame.f_locals
                info={'function':frame.f_code.co_name,'line':frame.f_lineno}
                for key in ('s','node','a'):
                    node=local.get(key)
                    if hasattr(node,'loc'):
                        info['jac_line']=node.loc.first_line
                        break
                frames.append(info)
                frame=frame.f_back
            errors.append(dict(module=Path(f.f_code.co_filename).name,reason=str(val[1]),frames=frames))
        return capture
    def trace(f,event,val):
        if f.f_code.co_filename in (vd.__file__,rc.__file__) and f.f_code.co_name=='fail':return capture
    sys.settrace(trace)
    try:p=compile_checkpoint_plan(arch)['access_plan']
    finally:sys.settrace(None)
    data=dict(sql_blocks=p['sql_blocks'],sql_regions=p['sql_regions'],recursive_calls=p['background_sql'].get('recursive_calls',{}))
    sha=hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()
    assert sha==record['catalog_sha256'],record['walker']
    return dict(walker=record['walker'],catalog_sha256=sha,errors=errors,programs={k:[dict(origin=d['path']['origin'],local=d['path'].get('local_name'),guards=len(d['guards']),line=d.get('line')) for d in prog['demands']] for k,prog in p['background_sql']['programs'].items()})
all_rows=[]
for app,info in json.loads((E/'review-1/fold.json').read_text())['catalogs'].items():
    cat=json.loads((E/app/'catalog.json').read_text())
    compiler=JacProgram()
    m=compiler.compile(cat['source'],no_cgen=True)
    assert not compiler.errors_had
    for w in info['walkers']:
        rec=next(r for r in cat['walkers']if r['walker']==w['name'])
        a=next(r for r in m.get_all_sub_nodes(u.Archetype) if r.name.value==w['name'])
        row=inspect_arch(a,rec)
        print(row['walker'],row['errors'],row['programs'],flush=True)
        all_rows.append(row)
with (E/'review-1/region-probe.json').open('x') as f:json.dump(all_rows,f,indent=2)
