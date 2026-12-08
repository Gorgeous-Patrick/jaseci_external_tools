"""Post-stop compiler diagnostics against exact measured generated app bytes."""
import hashlib,json,sys
from pathlib import Path
from jaclang.compiler.driver.program import JacProgram
from jaclang.compiler.frontend import unitree as u
from jaclang.runtime.ttg_output_tree import compile_effect_certificate
from jaclang.runtime.ttg_access_dependencies import compile_dependency_certificate

def ref(p):
 p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def run(planpath,out):
 plan=json.loads(Path(planpath).read_text());rows=[]
 for ci,name in enumerate(['CostCollect','PermissionVisit']):
  index=json.loads((Path(plan['RAM_root'])/'index-final.json').read_text())
  summaries=[json.loads(Path(r['summary']['path']).read_text()) for r in index['rows']]
  selected=next(s for s in reversed(summaries) if s['cell']['case_id']==plan['cases'][ci])
  src=Path(selected['source']['source_dir'])/'server.jac';before=ref(src)
  compiler=JacProgram();module=compiler.compile(str(src),no_cgen=True);assert not compiler.errors_had
  arch=next(a for a in module.get_all_sub_nodes(u.Archetype) if a.name.value==name)
  errors=[]
  code=compile_effect_certificate.__code__
  def trace(frame,event,arg):
   if frame.f_code is code:
    if event=='exception':errors.append(dict(type=arg[0].__name__,message=str(arg[1]),line=frame.f_lineno))
    return trace
   return None
  prior=sys.gettrace();sys.settrace(trace)
  try:cert=compile_effect_certificate(arch)
  finally:sys.settrace(prior)
  diag=[];dep=compile_dependency_certificate(arch,diag)
  assert before==ref(src)
  rows.append(dict(case=plan['cases'][ci],walker=name,source=before,effect_graph=dict(certified=cert is not None,caught_probe_exceptions=errors,source=ref(code.co_filename)),access_dependencies=dict(certified=dep is not None,diagnostics=diag,source=ref(compile_dependency_certificate.__code__.co_filename)),scope='Observed first decline path in each current generic prover; not a proof that all further obstacles disappear if that first check is fixed.'))
 Path(out).write_text(json.dumps(dict(passed=True,plan=ref(planpath),rows=rows,DB_used=False),indent=2)+'\n');print(json.dumps(rows))
if __name__=='__main__':run(*sys.argv[1:])
