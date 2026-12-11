"""External fixed-skip comparison for the current count model, not admission API.

The native enqueue prefix and three estimate blocks are copied verbatim as AST;
only the experiment ends before pool/snapshot/submission. Real model returns
are discarded in Shadow. No fake snapshot or completed worker is created.
"""
import ast
from collections import Counter
import copy
import hashlib
import inspect
import textwrap


def transformed_enqueue(original):
    source=textwrap.dedent(inspect.getsource(original))
    tree=ast.parse(source);function=tree.body[0]
    assert isinstance(function,ast.FunctionDef) and function.name=='enqueue'
    pool_positions=[i for i,n in enumerate(function.body) if isinstance(n,ast.Assign)
                    and any(isinstance(t,ast.Tuple) and [x.id for x in t.elts]==['pool','slots'] for t in n.targets)]
    assert len(pool_positions)==1
    job_positions=[i for i,n in enumerate(function.body) if isinstance(n,ast.Assign)
                   and any(isinstance(t,ast.Name) and t.id=='job' for t in n.targets)]
    assert len(job_positions)==1 and job_positions[0]>pool_positions[0]
    estimates=[]
    for n in function.body[job_positions[0]+1:]:
        if isinstance(n,ast.If) and any(isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute)
               and x.func.attr=='estimate' for x in ast.walk(n)):
            estimates.append(n)
    assert len(estimates)==3, 'Production estimate grammar changed; do not guess'
    prefix=function.body[:pool_positions[0]]
    original_prefix=ast.dump(ast.Module(body=prefix,type_ignores=[]),include_attributes=False)
    new=copy.deepcopy(function)
    new.body=copy.deepcopy(prefix)+ast.parse('job = {}\nslots = _fixed_skip_forbidden_slots').body+copy.deepcopy(estimates)+ast.parse('_fixed_skip_counts["completed_enqueue_prefix"] += 1\nreturn None').body
    transformed=ast.fix_missing_locations(ast.Module(body=[new],type_ignores=[]))
    assert ast.dump(ast.Module(body=new.body[:len(prefix)],type_ignores=[]),include_attributes=False)==original_prefix
    called_names={n.func.id for n in ast.walk(transformed) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)}
    assert '_background_pool' not in called_names and '_background_submit' not in called_names
    assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='_snapshot' for n in ast.walk(transformed))
    return transformed,dict(production_enqueue_sha256=hashlib.sha256(source.encode()).hexdigest(),
        prefix_AST_sha256=hashlib.sha256(original_prefix.encode()).hexdigest(),
        estimate_blocks_AST_sha256=hashlib.sha256(ast.dump(ast.Module(body=estimates,type_ignores=[]),include_attributes=False).encode()).hexdigest(),
        method='Same production prefix/three actual estimate blocks, externally ended before pool/snapshot; fixed-skip diagnostic only')


def install(arm,probe):
    from jaclang.runtime import ttg_access_plan as A
    from jaclang.runtime import ttg_sqlregion as M
    from jaclang.runtime import ttg_call_prediction as C
    from jaclang.data import pgwire
    assert arm in ('off','stub','shadow')
    counts=Counter();original_estimate=M.VisitCountModel.estimate;original_observe=M.VisitCountModel.observe
    def estimate(model,key):
        counts['estimate']+=1
        if arm=='shadow':original_estimate(model,key);counts['real_estimate']+=1
        return M.VisitEstimate(0,None)
    def observe(model,key,value):
        counts['observe']+=1
        if arm=='shadow':original_observe(model,key,value);counts['real_observe']+=1
    M.VisitCountModel.estimate=estimate;M.VisitCountModel.observe=observe
    def forbidden(*args,**kwargs):
        counts['forbidden_background']+=1
        raise AssertionError('Fixed-skip tried background SQL, snapshot or submit')
    class NoSlots:
        release=staticmethod(forbidden)
    transformed,binding=transformed_enqueue(A.BackgroundSQLRun.enqueue)
    namespace=dict(A.BackgroundSQLRun.enqueue.__globals__,_fixed_skip_counts=counts,_fixed_skip_forbidden_slots=NoSlots())
    exec(compile(transformed,'<bound-production-fixed-skip-enqueue>','exec'),namespace)
    A.BackgroundSQLRun.enqueue=namespace['enqueue']
    A.BackgroundSQLRun._snapshot=forbidden;A._background_submit=forbidden
    for name in ('run','run_batch'):
        original=getattr(pgwire.PgWireConnection,name)
        def query(connection,*args,_original=original,**kwargs):
            if probe.binding()[1]=='background_prefetch':forbidden()
            return _original(connection,*args,**kwargs)
        setattr(pgwire.PgWireConnection,name,query)
    def snapshot():
        # Only called after response or at exit; never a per-call hot timer.
        objects=(M.default_visit_model,C.default_call_model)
        return dict(arm=arm,counts=dict(counts),binding=binding,
            model_keys=sum(len(m._rows) for m in objects),
            model_history_rows=sum(sum(len(row[0]) for row in m._rows.values()) for m in objects),
            passed=not counts['forbidden_background'],action='fixed_skip',
            scope='Conditional HTTP increment under fixed-skip histories; not pure CPU, warm-admit cost, or ordinary Adaptive-vs-Base difference')
    return snapshot
