"""External fixed-SKIP control; no primary hot timers/full accuracy observer."""
from collections import Counter
from functools import wraps
import threading


def install(arm, parameters, probe):
    from jaclang.runtime import ttg_probability_model as M
    from jaclang.runtime import ttg_probability_runtime as R
    from jaclang.runtime import ttg_access_plan as A
    from jaclang.data import pgwire
    from concurrent.futures import ThreadPoolExecutor
    assert arm in ('off','stub','shadow')
    counts=Counter();profiles=[]
    real=M.ProbabilityModel(**parameters)
    neutral=M.Decision('skip','overhead_fixed_skip',None)
    class Engine:
        window=real.window;max_keys=real.max_keys;min_samples=real.min_samples
        def call(self,name,*args,**kwargs):
            counts['api_'+name]+=1
            if arm=='shadow':
                getattr(real,name)(*args,**kwargs);counts['real_'+name]+=1
            if name=='estimate':return real._empty_target_estimate
            if name=='estimate_need':return real._empty_target_estimate.need
            if name in ('decide','decide_merge','_explore_or'):return neutral
            return None
        def stats(self):return dict(overhead_control=True)
    for name in ('estimate','estimate_need','decide','decide_merge','_explore_or','observe','observe_pair'):
        def method(self,*args,_name=name,**kwargs):return self.call(_name,*args,**kwargs)
        setattr(Engine,name,method)
    engine=Engine();R.default_model=engine
    old_init=R.BackgroundProfile.__init__
    def init(profile,owner,engine_arg=None,limit=2048,**kwargs):
        assert not set(kwargs)-{'engine'}
        old_init(profile,owner,engine,limit);profiles.append(profile);counts['profiles']+=1
    R.BackgroundProfile.__init__=init
    # Retain actualnative record/feedback hooks; only the emitted speculation
    # program is forcedempty. Includes wholefinite and output_tree admission.
    for name in ('plan_block','plan'):
        original=getattr(R.BackgroundProfile,name)
        def forced(profile,*args,_original=original,_name=name,**kwargs):
            records,program=_original(profile,*args,**kwargs);counts[_name]+=1
            return records,dict(program,demands=[],block_admitted=False,selected_pair=None)
        setattr(R.BackgroundProfile,name,forced)
    def denied(*args,**kwargs):
        counts['guard_violations']+=1
        raise AssertionError('FixedSKIP attempted background submission/export')
    A._background_submit=denied
    A.BackgroundSQLRun._snapshot=denied
    # Defence for any legacy threaded prefetch path, independent of plan_block.
    old_submit=ThreadPoolExecutor.submit
    def submit(pool,fn,*args,**kwargs):
        if probe.binding()[0] is not None:
            funcs=[x for x in (fn,*args[:3]) if callable(x)]
            if any(getattr(x,'__qualname__','')=='warm_background_prefetch.<locals>.started' for x in funcs):
                return old_submit(pool,fn,*args,**kwargs)  # Existing native startup barrier only; noSQL/job.
            names=' '.join(str(getattr(x,'__module__',''))+'.'+str(getattr(x,'__qualname__','')) for x in funcs).lower()
            if 'prefetch' in names or 'ttg_' in names or str(getattr(pool,'_thread_name_prefix','')).startswith('jac-sql'):
                return denied()
        return old_submit(pool,fn,*args,**kwargs)
    ThreadPoolExecutor.submit=submit
    def guard_sql(connection):
        role=probe.binding()[1]
        if role=='background_prefetch' or 'prefetch' in str(connection.application_name).lower():denied()
    for name in ('run','run_batch'):
        original=getattr(pgwire.PgWireConnection,name)
        @wraps(original)
        def query(connection,*args,_original=original,**kwargs):
            guard_sql(connection);return _original(connection,*args,**kwargs)
        setattr(pgwire.PgWireConnection,name,query)
    def snapshot():
        # Called ONLY in postresponse drain/exit, never from timed dispatch.
        return dict(arm=arm,counts=dict(counts),profile_errors=sum(p.stats['errors'] for p in profiles),
            real_target_keys=len(real._targets),real_history_rows=sum(len(v) for v in real._targets.values()),
            real_pair_keys=len(real._pairs),fixed_action='skip',guard_passed=not counts['guard_violations'],
            scope='Native-observation modelwork underallskip; NOexecutedworker/servicecost histories or warmadmit/contention coverage')
    return snapshot


def compact_project(state,capture=None):
    """No model/probability/block_policy/registry projection in timed HTTP."""
    bg=state.fusion.get('background_sql',{})
    return dict(errors=list(state.errors),payload_error_count=sum('payload_error'in p for p in state.plans),
        fusion={**{k:state.fusion[k] for k in ('enabled','effective_mode') if k in state.fusion},
                'background_sql':{k:v for k,v in bg.items() if type(v) is int}},
        probability_model_registry_serialization='omitted_uniformly')
