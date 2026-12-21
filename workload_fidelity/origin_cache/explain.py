from pathlib import Path
import sys, json, tempfile
from jaclang.compiler.driver.program import JacProgram
from jaclang.compiler.frontend import unitree as u
from jaclang.runtime.ttg_dependencies import compile_checkpoint_plan
from jaclang.runtime.ttg_visit_dependencies import compile_visit_certificate
def check(source,walker,label):
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'server.jac'
        p.write_text(source.split('import from native_suite')[0])
        c=JacProgram()
        m=c.compile(str(p),no_cgen=True)
        assert not c.errors_had,[str(e) for e in c.errors_had]
        a=next(a for a in m.get_all_sub_nodes(u.Archetype) if a.name.value==walker)
        plan=compile_checkpoint_plan(a)['access_plan']
        diag=[]
        def trace(f,event,arg):
            if f.f_code.co_name=='fail' and event=='call' and f.f_code.co_filename.endswith('ttg_visit_dependencies.py'):
                caller=f.f_back
                diag.append((caller.f_code.co_name,caller.f_lineno))
                while caller:
                    if caller.f_code.co_name=='statements':
                        diag.append(caller.f_locals['s'].loc.first_line)
                        break
                    caller=caller.f_back
        sys.setprofile(trace)
        try:cert=compile_visit_certificate(a,diag)
        finally:sys.setprofile(None)
        print(walker,label,'blocks=',[b['kind'] for b in plan['sql_blocks'].values()],'regions=',len(plan.get('sql_regions',{})), 'diagnostics=',diag,'cert=',bool(cert),flush=True)
for app,walker,n in [('contao_navigation','NavigationVisit','CT'),('typo3_menu','TypoMenuVisit','T3')]:
    src=Path(__file__).parent/app/'server.jac'
    check(src.read_text(),walker,'origin-cache')
