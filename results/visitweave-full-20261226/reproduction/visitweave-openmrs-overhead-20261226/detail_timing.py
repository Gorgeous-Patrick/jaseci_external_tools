"""Nested markers for string binding and exclusion-set copying in the original methods."""
from openmrs_timing import before_wait
import openmrs_timing as t
import os,inspect,ast,hashlib,functools
from pathlib import Path

def mark_expression(f,assignment,name,emit):
    assert f.__closure__ is None
    lines,start=inspect.getsourcelines(f)
    tree=ast.parse(''.join(lines))
    old=ast.dump(tree)
    found=[]
    for item in list(ast.walk(tree)):
        for attr,body in ast.iter_fields(item):
            if not isinstance(body,list):continue
            for i,v in enumerate(body):
                if isinstance(v,ast.Assign) and ast.unparse(v.targets[0])==assignment:
                    found.append((body,i,v))
    (body,i,n),=found
    assert 'excluded' in ast.unparse(n)
    func='_vw_marker_'+name
    def mark(s):
        return ast.copy_location(ast.parse(func+'('+repr(s)+')').body[0],n)
    body[i:i+1]=[mark(name),n,mark(name+'_end')]
    class Check(ast.NodeTransformer):
        def visit_Expr(self,node):
            return None if isinstance(node.value,ast.Call) and getattr(node.value.func,'id',None)==func else node
    import copy
    assert ast.dump(Check().visit(copy.deepcopy(tree)))==old
    ast.increment_lineno(tree,start-1)
    g=f.__globals__
    assert func not in g
    g[func]=emit
    scope={}
    exec(compile(ast.fix_missing_locations(tree),f.__code__.co_filename,'exec'),g,scope)
    return scope[f.__name__]
def install():
    if Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG']).name!='service-config-2.json':return
    from jaclang.runtime import ttg_access_plan as ap,ttg_recursive_call_runtime as rc
    from jaclang.data import pgwire
    import continuation_probe as sink
    def front(s):
        now=t.clock()
        t.events.append((sink.binding()[0],s,now))
    ap.enqueue=ap.BackgroundSQLRun.enqueue=mark_expression(ap.enqueue,'excluded','owner_copy',front)
    f=ap._background_work_impl
    cell=dict(zip(f.__code__.co_freevars,f.__closure__))['original_work']
    cell.cell_contents=mark_expression(cell.cell_contents,'seen','outer_seen',t.record)
    rc.call_paths=mark_expression(rc.call_paths,'(puts, ids, seen)','inner_seen',t.record)
    t.install()
    # Timestamp the original function, hash only the SQL text and parameter names
    # outside its interval. Never save arguments, SQL text or data values.
    orig=pgwire._named_to_positional
    @functools.wraps(orig)
    def wrapper(sql,params):
        if getattr(t.local,'trace',None) is None:return orig(sql,params)
        ts=t.clock()
        answer=orig(sql,params)
        te=t.clock()
        tok=hashlib.sha256(sql.encode()).hexdigest() if len(sql)>300 else None
        t.record('scan',ts,te,len(sql),tok,sorted(params) if tok else [])
        return answer
    pgwire._named_to_positional=wrapper
