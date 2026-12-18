"""Count wire exchanges in completed worker windows on the single background thread.
No inference from publication to usage. Keep control-only jobs and mixed batches distinct."""
from study import *
from collections import Counter,defaultdict
from fold import savecsv
import statistics
def kind(sql):
    s=' '.join(sql.split()).strip().upper()
    if s.startswith(('BEGIN ','SET TRANSACTION ','SET LOCAL ','ROLLBACK','DISCARD ','SELECT PG_BACKEND_PID()')):return 'control'
    if s.startswith('SELECT A.ID, A.KIND'):return 'payload'
    return 'read'
def run(folder):
    eventrows=[json.loads(l) for l in (D/'events.jsonl').read_text().splitlines()]
    rows=[]; check=[]
    for e in eventrows:
        if not e.get('accepted','').startswith('formal-cell-dbtime-'):continue
        summary=read(e['summary']['path']);p=Path(e['summary']['path']).parent
        keys={r['request_id']:r['operation_id'] for w in summary['workflows'] if w['phase']=='evaluation' for r in w['business_requests']}
        pid=summary['business_pid']
        stats=defaultdict(Counter);pending={};threads=set()
        for l in (p/f'server-2-process-{pid}.events.jsonl').open():
            r=json.loads(l);rid=r.get('origin_request_id')
            if rid not in keys:continue
            op=keys[rid];z=stats[op]
            if r['kind']=='dependency_outcome':
                z['promotions']+=r['summary']['promoted_count']
            if r['kind']=='background_sql_job':
                jid=r['job_id'];ne=r['native_event']
                if r['phase']=='started':
                    threads.add(ne['worker_thread']);assert rid not in pending
                    pending[rid]=dict(jid=jid,block=ne.get('sql_block_id'),sequence=[],start=r['timestamp_ns'],failed=False)
                if r['phase']=='failed':pending[rid]['failed']=True
                if r['phase']=='finished':
                    v=pending.pop(rid);assert jid==v['jid']
                    q=v['sequence']
                    z['started_jobs']+=1
                    if not q:z['zero_exchange_jobs']+=1
                    elif all(x=='control' for x in q):
                        z['only_control_jobs']+=1
                        z['only_control_job_exchanges']+=len(q)
                        z['only_control_jobs_block' if v['block'] else 'only_control_jobs_no_block']+=1
                    else:z['data_jobs']+=1
                    if v['failed']:
                        z['failed_without_sql']+=1;assert not q
            if r['kind']=='db_protocol_exchange':
                if r['role']=='foreground':
                    z['fg']+=1
                    continue
                assert r['role']=='background_prefetch'
                assert rid in pending and pending[rid]['start']<=r['send_ns']<=r['ready_ns']
                k=set(map(kind,r['sqls']))
                typ='control' if k=={'control'} else 'payload' if 'payload' in k else 'read'
                z['bg']+=1;z[typ]+=1;z[typ+'_protocol_ms']+=(r['ready_ns']-r['send_ns'])/1e6
                pending[rid]['sequence'].append(typ)
        assert not pending
        totals=Counter()
        for op,z in stats.items():
            assert z['bg']==z['control']+z['read']+z['payload']
            totals.update(z)
        assert totals['fg']+totals['bg']==sum(q['actual_Ready_cycles'] for q in summary['business_request_metrics']if q['request']in keys)
        stats['ALL']=totals
        for op,z in stats.items():
            rows.append(dict(app=summary['cell']['app'],mode=summary['mode'],repeat=summary['cell']['repeat'],op=op,**{k:v/8 for k,v in z.items()}))
        check.append(dict(sample=p.name,threads=len(threads),worker_windows=totals['started_jobs'],matched_bg=totals['bg']))
    assert len(check)==48
    cols=sorted({k for r in rows for k in r}-{'app','mode','repeat','op'})
    for r in rows:
        for k in cols:r.setdefault(k,0)
    savecsv(folder/'worker-process.csv',rows)
    savecsv(folder/'worker-proof.csv',check)
    agg=[]
    for a,m,op in sorted(set((r['app'],r['mode'],r['op'])for r in rows)):
        values=[r for r in rows if (r['app'],r['mode'],r['op'])==(a,m,op)]
        assert len(values)==3
        agg.append(dict(app=a,mode=m,op=op,**{k:statistics.mean(v[k] for v in values) for k in cols}))
    savecsv(folder/'worker-mean.csv',agg)
if __name__=='__main__':run(D/sys.argv[1])
