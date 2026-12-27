"""Read-only timestamps in the business process. No replacement algorithm or cache."""
import os, json, time, threading, functools, atexit, inspect, ast
from pathlib import Path
clock = time.perf_counter_ns
cpu = time.thread_time_ns
local = threading.local()
events = []
jobs = {}

def record(stage, *details):
    t = getattr(local,'trace',None)
    if t is not None:
        t.append((stage,clock(),cpu(),*details))

def split_validation(module):
    # Keep the original AST intact, inserting only phase observations between loops.
    f = module.validate_recursive_rows
    src, first = inspect.getsourcelines(f)
    tree = ast.parse(''.join(src))
    fn = tree.body[0]
    cuts={208:'rows',270:'arity_probe',302:'source_rules',331:'reachability'}
    body=[]
    for node in fn.body:
        lineno=node.lineno+first-1
        if lineno in cuts:
            stmt=ast.parse('_vw_mark('+repr(cuts.pop(lineno))+')').body[0]
            body.append(ast.copy_location(stmt,node))
        body.append(node)
    assert not cuts
    original = ast.dump(tree)
    fn.body = body
    proof = ast.parse(''.join(src))
    proof.body[0].body=[x for x in body if not (isinstance(x,ast.Expr) and isinstance(x.value,ast.Call) and getattr(x.value.func,"id",None)=="_vw_mark")]
    assert ast.dump(proof)==original
    ast.increment_lineno(tree, first-1)
    gl=dict(vars(module), _vw_mark=record)
    exec(compile(ast.fix_missing_locations(tree),f.__code__.co_filename,'exec'),gl)
    module.validate_recursive_rows=gl[f.__name__]

def install():
    if Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG']).name != 'service-config-2.json':
        return
    import continuation_probe as sink
    from jaclang.runtime import ttg_access_plan as ap, ttg_recursive_call_rows as vr
    import probe123 as pp, bg_prepared
    from jaclang.data.pgwire import PgWireConnection
    assert ap.BackgroundSQLRun.enqueue is ap.enqueue
    target=Path(os.environ['VW_OPENMRS_TIMING'])
    original_enqueue=ap.BackgroundSQLRun.enqueue
    @functools.wraps(original_enqueue)
    def enqueue(self,*a,**kw):
        if kw.get('recursive') is None:
            return original_enqueue(self,*a,**kw)
        start=clock()
        try:return original_enqueue(self,*a,**kw)
        finally:
            end=clock()
            events.append((sink.binding()[0],'enqueue',start,end))
    ap.BackgroundSQLRun.enqueue=enqueue
    def owner_time(mod,name):
        original=getattr(mod,name)
        @functools.wraps(original)
        def timed(*args,**kw):
            begin=clock()
            result=original(*args,**kw)
            stop=clock()
            events.append((sink.binding()[0],name,begin,stop))
            return result
        setattr(mod,name,timed)
    owner_time(ap.BackgroundSQLRun,'_bind_sql_block')
    owner_time(ap.BackgroundSQLRun,'_snapshot')
    owner_time(ap,'_background_wait_keys')
    original_submit=ap._background_submit
    def submit(pool,job):
        jobs[job['job_id']]=(sink.binding()[0],clock())
        return original_submit(pool,job)
    ap._background_submit=submit
    original_work=ap._background_work
    def work(job):
        rid,submit=jobs.pop(job['job_id'])
        local.trace=[]
        record('start')
        try:
            return original_work(job)
        finally:
            record('end')
            events.append((rid,'worker',submit,local.trace))
            local.trace=None
    ap._background_work=work
    def observe(obj,name,start,end,info=None):
        old=getattr(obj,name)
        @functools.wraps(old)
        def wrap(*args,**kwargs):
            if getattr(local,'trace',None) is None:
                return old(*args,**kwargs)
            record(start)
            result=old(*args,**kwargs)
            if info: record(end,*info(result))
            else: record(end)
            return result
        setattr(obj,name,wrap)
    split_validation(vr)
    from jaclang.data import pgwire
    event0=pgwire.pgwire_batch_event
    def marker(e):
        phase=e['phase']
        trace=phase in ('send','ready') and getattr(local,'trace',None) is not None
        if trace:record(phase+'_event')
        result=event0(e)
        if trace:record(phase+'_event_end')
        return result
    pgwire.pgwire_batch_event=marker
    observe(ap,'_background_tree_query','sql','post_sql')
    observe(pp.PgStore,'_main','main','post_main')
    import shape
    observe(shape,'project','type_project','post_type_project')
    observe(pp,'joined','project','project_done')
    observe(bg_prepared,'finish','setup','post_finish')
    observe(PgWireConnection,'run_batch','wire_call','post_wire')
    observe(pp,'unpack','unpack','post_unpack',lambda x:(len(x[0]),len(x[1])))
    observe(ap,'_background_tree_paths','pre_validate','post_paths',
            lambda x:(len(x['puts']),len(x['ids']),len(x['coverage'])))
    observe(vr,'validate_recursive_rows','validate_rows','make_keys',
            lambda x:(len(x[0]),len(x[1])))
    observe(pp.PgStore,'load_full','select_raw','cleanup')
    orig_drain=ap.BackgroundSQLRun.drain
    def drain(self,*a,**kw):
        if not self.pending:return orig_drain(self,*a,**kw)
        before=self.counts['completed']
        t=clock()
        result=orig_drain(self,*a,**kw)
        if self.counts['completed']>before:
            events.append((sink.binding()[0],'publish',t,clock()))
        return result
    ap.BackgroundSQLRun.drain=drain
    def flush():
        global events
        if events:
            batch=events
            events=[]
            with target.open('a') as f:
                for e in batch: f.write(json.dumps(e,separators=(',',':'))+'\n')
    after=sink.drain_after_response
    def finish(*a,**kw):
        r=after(*a,**kw)
        flush()
        return r
    sink.drain_after_response=finish
    atexit.register(flush)


def before_wait():
    if Path(os.environ["TTG_ACCURACY_SERVICE_CONFIG"]).name != "service-config-2.json":return
    import continuation_probe as sink
    # Use the existing official send/Ready and first Future.result timestamps.
    old_event=sink.event
    def event(kind,**fields):
        if kind=='db_protocol_exchange':
            rid,role,_=sink.binding()
            if fields.get('send_ns') is not None:
                events.append((rid,'pg',role,fields['send_ns'],fields['ready_ns']))
                if role=='background_prefetch':record('after_wire_event')
        elif kind in ('db_wait_prefetch','db_wait_join_scope'):
            events.append((sink.binding()[0],kind,fields['wait_start_ns'],fields['wait_end_ns']))
        result=old_event(kind,**fields)
        if kind=='db_protocol_exchange':
            record('after_protocol_log')
        return result
    sink.event=event
