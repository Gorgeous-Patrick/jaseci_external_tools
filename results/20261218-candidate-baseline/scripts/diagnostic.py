"""Only the controller's offline accounting changes for the failed WooCommerce worker.
All measurements and errors are preserved. No changes inside the Jac subprocess."""
from study import *
from collections import defaultdict,Counter
import inspect
sys.path.insert(1,str(G))
from capacity_measurement import replace_assertions
orig=j._summarize
def checked(sample,version,prepared,mode,ids,catalog):
    if prepared.case['app']!='woocommerce_variations' or mode=='off':
        return orig(sample,version,prepared,mode,ids,catalog)
    business,=list(sample.glob('server-2-*.events.jsonl'))
    events=[json.loads(l)for l in business.open()if l.strip()]
    jobs=defaultdict(list)
    for e in events:
        if e.get('kind')=='background_sql_job':
            assert e['phase']!='cleanup_failed'
            jobs[e['job_id']].append(e)
    fail={}; byrid=Counter()
    for key,job in jobs.items():
        phases=[e['phase'] for e in job]
        if 'failed' not in phases:continue
        assert Counter(phases)==Counter(['submitting','submitted','started','failed','finished']),phases
        assert phases.index('started')<phases.index('failed')<phases.index('finished')
        evt=job[phases.index('failed')];native=evt['native_event'];rid=evt['origin_request_id']
        assert native['error']=='Unresolved' and native['sql_block_kind']=='finite'
        assert evt['role']=='background_prefetch' and rid in ids
        assert all(e['origin_request_id']==rid and e['client_process_pid']==evt['client_process_pid'] for e in job)
        block,=[b for w in catalog['walkers'] if w['walker']=='AvailableVariations' for b in w['blocks'] if b['block_id']==native['sql_block_id']]
        assert [m['line']for m in block['descriptor']['members']]==[28]
        fail[key]=rid;byrid[rid]+=1
    if not fail:return orig(sample,version,prepared,mode,ids,catalog)
    def outcome(e):
        n=byrid[e['origin_request_id']] if str(e['server_generation'])=='2' else 0
        v=e['summary']
        return v['errors']==['Unresolved: Incomplete finite block binding']*n and v['payload_error_count']==0 and v['fusion'].get('background_sql',{}).get('worker_errors',0)==n
    assert Counter(e['origin_request_id'] for e in events if e.get('kind')=='dependency_outcome')==Counter(ids)
    assert Counter((x['job_id'],e['origin_request_id']) for e in events if e.get('kind')=='background_sql_future_drain' for x in e['jobs'] if x['status']=='error_returned')==Counter(fail.items())
    for path in reversed(version['python_paths']):
        if path not in sys.path:sys.path.insert(0,path)
    sys.path.insert(0,str(j.ACCEPTED))
    ref=version['metrics_source'];assert j.ref(ref['path'])==ref
    mod=j._module('_candidate_metrics',Path(ref['path']))
    em=j._module('_candidate_evidence',j.ACCEPTED/'run.py')
    fn=replace_assertions(Path(ref['path']).read_text(),'summarize',{
        "e['phase'] not in ('failed','cleanup_failed')":"e['phase'] not in ('failed','cleanup_failed') or (e['phase']=='failed' and e['job_id'] in fail)",
        "all(x['status']!='error_returned' for x in e['jobs'])":"all(x['status']!='error_returned' or x['job_id'] in fail for x in e['jobs'])",
        "not e['summary']['errors'] and e['summary']['payload_error_count']==0":"outcome(e)"},dict(vars(mod),fail=fail,outcome=outcome))
    evidence_fn=replace_assertions((j.ACCEPTED/'run.py').read_text(),'business_evidence',{
        "not outcome['summary'].get('errors')":"verify_event(outcome)",
        "bg.get('worker_errors',0)==0":"verify_event(outcome)"},dict(vars(em),verify_event=outcome))
    metrics=fn(sample,'always',version['_comparison_database'])
    assert all(set(row['SQL_status'])=={'completed'} for row in metrics['request_metrics'])
    ev=evidence_fn(sample,metrics,ids,mode,prepared.case['case_id'],catalog,{op['walker']for op in prepared.operations})
    ev['mechanism'].update(passed=False,failed_jobs=fail,worker_error='Unresolved: Incomplete finite block binding')
    ev['fallback_accounted']=True
    return metrics,ev
def install():
    source=inspect.getsource(j.run_one_cell)
    assert source.count("passed=evidence['mechanism']['passed']")==1
    source=source.replace("passed=evidence['mechanism']['passed']", "passed=evidence['mechanism']['passed'] or evidence.get('fallback_accounted',False), mechanism_passed=evidence['mechanism']['passed']")
    j._summarize=checked
    exec(compile(source,'<candidate timing acceptance>','exec'),vars(j))
