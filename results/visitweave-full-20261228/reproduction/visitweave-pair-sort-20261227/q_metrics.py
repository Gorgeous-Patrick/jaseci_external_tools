"""Native live-wire accounting with honest API/batch timing scopes."""
from collections import Counter,defaultdict
import json,sys
from pathlib import Path
OWN=Path(__file__).resolve().parent
sys.path.insert(0,str(OWN.parent/'ttg-background-batching-performance-20261117'))
from accounting import sql_kind,purpose

def lines(directory,pattern):return [json.loads(l)for p in sorted(Path(directory).glob(pattern))for l in p.read_text().splitlines()if l.strip()]
def summarize(directory,variant,database):
    req=json.loads((Path(directory)/'requests.json').read_text());requests={(str(r['server_generation']),r['request']):r for r in req if r.get('server_generation')is not None}
    calls=lines(directory,'live-wire-*.api.jsonl');ev=lines(directory,'live-wire-*.batch.jsonl');assert not lines(directory,'live-wire-*.errors.jsonl')
    for g in [*calls,*ev]:assert g['GIL']==dict(gil_enabled=False,Py_GIL_DISABLED=1)
    batches=defaultdict(list)
    for row in ev:batches[(row['identity']['client_process_pid'],row['event']['connection_id'],row['event']['batch_id'])].append(row)
    units=[];statements=[]
    for c in calls:
        assert c['backend_pid']is not None and c['database']==database
        assert c['ready_messages']==1 and c['actual_ready_ns']is not None,'Single API call lacks actual Z'
        assert c['command_complete']+c['error_messages']+c['empty_messages']==1,'Unexpected single-statement protocol outcome'
        u=dict(identity=c,backend_pid=c['backend_pid'],start=c['api_start_ns'],end=c['actual_ready_ns'],kind='single',api_wall_ns=c['api_wall_ns']);units.append(u)
        statements.append(dict(identity=c,sql=c['sql'],status='error'if c['error_messages']else'empty'if c['empty_messages']else'completed'))
    for rows in batches.values():
        send=[r for r in rows if r['event']['phase']=='send'];ready=[r for r in rows if r['event']['phase']=='ready'];assert len(send)==len(ready)==1
        a,z=send[0],ready[0];e=z['event'];assert a['identity']==z['identity']and a['backend_pid']==z['backend_pid']and z['database']==database
        if e.get('simple_query'):
            assert a['event']['simple_query'] and a['event']['sync_count']==e['sync_count']==0
            assert e['sendall_count']==e['ready_count']==1 and e['send_ns']<=e['ready_ns']
            stmt,=e['statements']
            assert stmt['sql']==stmt['pos_sql'] and not stmt['parameter_count']
            assert stmt['sql'].startswith('SELECT a.*,b.* FROM (') and e['transaction_status']=='T'
            assert a['identity']['role']=='background_prefetch' and stmt['status']=='completed'
        else:
            assert e['sendall_count']==e['sync_count']==e['ready_count']==1 and e['send_ns']<=e['ready_ns']
        units.append(dict(identity=a['identity'],backend_pid=a['backend_pid'],start=e['send_ns'],end=e['ready_ns'],kind='batch',batch_wall_ns=e['ready_ns']-e['send_ns']))
        for s in e['statements']:
            assert s['elapsed_ns']is None and s['status']in ('completed','empty','error','skipped')
            statements.append(dict(identity=a['identity'],sql=s['pos_sql'],status=s['status']))
    def k(i):return(str(i['server_generation']),i.get('origin_request_id'))
    rpc=[]
    for key,r in requests.items():
        uu=[u for u in units if k(u['identity'])==key];ss=[s for s in statements if k(s['identity'])==key]
        fg=[u for u in uu if u['identity']['role']=='foreground'];bg=[u for u in uu if u['identity']['role']=='background_prefetch']
        for b in bg:
            peers=[f for f in fg if f['identity']['origin_request_id']==b['identity']['origin_request_id']];assert peers
            assert b['identity']['actual_executor']=='thread'and b['identity']['client_process_pid']in {f['identity']['client_process_pid']for f in peers}
            assert b['identity']['thread_id']not in {f['identity']['thread_id']for f in peers}and b['backend_pid']not in {f['backend_pid']for f in peers}
        if variant=='off':assert not bg
        for u in uu:
            assert r['start_ns']<=u['start']<=u['end']<=r['post_response_drain']['end_ns']
            if u['identity']['role']=='foreground':assert u['end']<=r['end_ns']
        kinds=Counter(sql_kind(s['sql'])for s in ss);states=Counter(s['status']for s in ss)
        rpc.append(dict(request=r['request'],server_generation=r['server_generation'],regime=r['regime'],HTTP_ms=r['http_e2e_ms'],SQL_observed_sent=len(ss),SQL_kind=dict(kinds),SQL_status=dict(states),actual_Ready_cycles=len(uu),single_API_calls=sum(u['kind']=='single'for u in uu),actual_batch_API_exchanges=sum(u['kind']=='batch'for u in uu),single_API_wall_ns=sum(u.get('api_wall_ns',0)for u in uu),actual_batch_send_Ready_wall_ns=sum(u.get('batch_wall_ns',0)for u in uu),purpose=dict(Counter(purpose(s['sql'])for s in ss))))
    events=lines(directory,'server-*.events.jsonl');outcomes=[]
    for e in events:
        if e['kind']=='background_sql_export_failure':raise AssertionError('Snapshot export failure')
        if e['kind']=='background_sql_job':assert e['phase']not in ('failed','cleanup_failed')
        if e['kind']=='background_sql_future_drain':assert all(x['status']!='error_returned'for x in e['jobs'])
        if e['kind']=='dependency_outcome':assert not e['summary']['errors']and e['summary']['payload_error_count']==0;outcomes.append(e)
    assert calls and rpc
    return dict(passed=True,request_metrics=rpc,native_outcomes=outcomes,definitions=dict(single='Entry-to-return API wall, NOT actual send-to-Ready or pure DB time. C/E/Z frames observed directly; incomplete/unknown outcomes rejected.',batch='Actual existing driver send-to-Ready interval once per batch. No per-statement wall, no TCP-packet claim.',SQL='One statement observed by single C/E/I outcome plus all actual batch statement statuses, including skipped. Original Bind values omitted.',model='Actual nested background_sql.probability counters, not publication=hit.'))
