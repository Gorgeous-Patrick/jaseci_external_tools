import json
from pathlib import Path
from jaclang.compiler.driver.program import JacProgram
from jaclang.compiler.frontend import unitree as u
from jaclang.runtime.ttg_visit_dependencies import compile_visit_certificate
root=Path('/home/baichuan/jaseci/jaseci_external_tools/conditional_business_suite')
for app,walker in [('erpnext_cost_rollup','CostCollect'),('openfga_check','PermissionVisit')]:
 p=JacProgram();m=p.compile(str(root/app/'app/server.jac'),no_cgen=True)
 assert not p.errors_had,[str(x) for x in p.errors_had]
 a=next(a for a in m.get_all_sub_nodes(u.Archetype) if a.name.value==walker)
 d=[];c=compile_visit_certificate(a,d)
 print(json.dumps(dict(app=app,diagnostics=d,certificate=c)),flush=True)
