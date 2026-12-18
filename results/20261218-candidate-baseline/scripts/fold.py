"""Only after termination. Exact SHA/order, phase, request, protocol/server and outcome checks."""
import csv,statistics,collections,gzip,sys,os
from study import D,W,R,j,apps,modes,read,write,analyze
import json
from statistics import mean

def savecsv(path,rows):
    with path.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        w.writeheader();w.writerows(rows)

def mean_values(values):
    return mean(values) if all(v is not None for v in values) else None

def collect(out):
    out.mkdir()
    plan=read(D/'plan.json')
    for x in plan['source']:assert j.ref(x['path'])['sha256']==x['sha256'],x
    records=[json.loads(l) for l in (D/'events.jsonl').read_text().splitlines()]
    accepted=[x for x in records if 'accepted' in x and 'pilot' not in x['accepted']]
    assert records[-1].get('finished') and len(accepted)==96
    ordered=[f'formal-cell-{stage}-{i}-{r}-{modes[(i+r+k)%4]}'for stage in plan['stages']for i in range(4) for r in range(3)for k in range(4)]
    assert [x['accepted']for x in accepted]==ordered
    rows=[];operations=[];refs=[];detail=[];pids=set();catalogs={};total_requests=0;fail_counts=collections.Counter()
    for a in apps:
        meta=read(D/a/'case.json')
        walkers={o['walker'] for o in meta['operations']}|set(meta['fixture_metadata']['catalog_helper_walkers'])
        catalog=read(D/a/'catalog.json')
        names=[w for w in catalog['walkers']if w['walker'] in walkers]
        assert {w['walker'] for w in names}==walkers
        catalogs[a]=dict(nodes=meta['fixture_metadata']['nodes'],edges=meta['fixture_metadata']['edges'],
            operations=[o['op_id'] for o in meta['operations']],walkers=[dict(name=w['walker'],regions=len(w['regions']),
            recursive=len(w['recursive_calls']),sites=[[m['line']for m in b['descriptor']['members']] for b in w['blocks']]) for w in names])
    for n,x in enumerate(accepted):
        path=D/apps[(n//12)%4]/x['accepted']
        receipt=path/('recovered.json' if x.get('accounting_recovery') else 'summary.json')
        assert j.ref(receipt)==x['summary']
        s=read(receipt)
        if x.get('accounting_recovery'):
            assert s['original_failed_accounting']['ref']==j.ref(path/'summary.json')
            assert s['workflows']==read(path/'summary.json')['workflows']
        assert s['passed'] and s['native_and_physical_oracles_passed'] and not s['cleanup_errors']
        assert s['stopped']['after']['pg_status']==3 and not s['stopped']['after']['pidfile_exists']
        assert len(x['children'])==3 and all(rc==0 for pid,rc in x['children'])
        assert s['business_pid']==x['children'][1][0] and s['business_pid'] not in pids
        pids.add(s['business_pid'])
        app=s['cell']['app']; mode=s['mode']; stage=plan['stages'][n//48]; rep=s['cell']['repeat']
        print(n,stage,app,rep,mode,flush=True)
        assert j.ref(path/'block-evidence.json')==s['block_evidence']
        assert j.ref(path/'metrics.json')==s['metrics']
        assert j.ref(D/app/'catalog.json')==s['catalog']
        b=read(path/'block-evidence.json')
        assert b['mechanism']==s['mechanism']
        failures=s['mechanism'].get('failed_jobs',{})
        assert bool(failures)!=s['mechanism']['passed']
        if failures:assert app=='woocommerce_variations' and mode!='off'
        scopes=collections.defaultdict(collections.Counter)
        for z in s['mechanism']['scopes']:
            scopes[z['request_id']].update(z['counts'])
        regions=collections.Counter()
        for evt in b['job_events']:
            ne=evt.get('native_event',evt)
            if ne.get('phase')=='started' and ne.get('sql_region_id'):regions[evt['origin_request_id']]+=1
        metrics={m['request']:m for m in s['business_request_metrics']}
        assert len(s['workflows'])==11
        assert [w['phase']for w in s['workflows']]==['cold','warmup','warmup']+['evaluation']*8
        rd=None;source=dict(summary=x['summary'],duration_s=x['elapsed'],children=x['children'])
        if stage=='dbtime':
            summary=path/'analysis/summary.json'
            if not summary.exists():analyze(path)
            v=read(summary)
            assert v['passed'] and v['cell']==s['cell'] and v['business_pid']==s['business_pid']
            assert v['bindings'][0]['sha256']==x['summary']['sha256']
            assert v['bindings'][1]['sha256']==j.ref(path/'pg.log.gz')['sha256']
            assert v['bindings'][2]['sha256']==j.ref(W.parent/'visitweave-scale-db-20261215/analyze_cell.py')['sha256']
            rp=path/'analysis/requests.jsonl.gz'
            assert j.ref(rp)['sha256']==v['outputs']['requests']['sha256']
            rd={r['request_id']:r for r in map(json.loads,gzip.open(rp,'rt'))}
            assert set(rd)==set(metrics)
            source.update(analysis=j.ref(summary),log=j.ref(path/'pg.log.gz'))
        refs.append(source)
        ident=dict(app=app,stage=stage,mode=mode,repeat=rep,business_pid=s['business_pid'])
        per_op=collections.defaultdict(list)
        all_ids=[]
        for w in s['workflows']:
            assert [o['operation_id']for o in w['business_requests']]==catalogs[app]['operations']
            for r in w['business_requests']:
                total_requests+=1
                assert r['business_oracle_passed'] and r['post_response_drain']['pending']==0
                rid=r['request_id']; all_ids.append(rid)
                failed=sum(rid==v for v in failures.values())
                fail_counts[stage,w['phase']]+=failed
                if w['phase']!='evaluation':continue
                m=metrics[rid];c=scopes[rid]
                assert failed==c['worker_errors']
                point=dict(http_ms=r['http_ms'],drain_ms=r['post_response_drain_wall_ms'],ready=m['actual_Ready_cycles'],sql_sent=m['SQL_observed_sent'],
                    jobs=c['enqueued'],completed=c['completed'],worker_errors=failed,regions=regions[rid],
                    waits=c['block_wait_count'],wait_ready=c['block_wait_ready'],wait_ms=c['block_wait_ns']/1e6,
                    paths_published=c['published_paths'],payloads_published=c['published_payloads'])
                if rd is not None:
                    u=rd[rid]
                    assert u['operation_id']==r['operation_id'] and u['exchanges']==point['ready'] and u['sql_sent']==point['sql_sent']
                    point.update({k:u[k]for k in ['foreground_exchanges','background_exchanges','server_processing_sum_ms',
                        'foreground_server_ms','background_server_ms','all_protocol_union_ms','foreground_protocol_ms','background_protocol_ms',
                        'protocol_after_response_ms','protocol_overlap_ms','sql_error','server_missing_execute_durations','handled_snapshot_cancellations']})
                per_op[r['operation_id']].append(point)
                detail.append(dict(**ident,workflow_index=w['index'],request_id=rid,op=r['operation_id'],**point))
        assert len(set(all_ids))==len(all_ids)==len(metrics)
        source['coefficient_events']=len(s['estimator_binding_evidence'])
        source['region_jobs_started']=sum(regions.values())
        source['region_trace_count']=sum(len(z['region_traces']) for z in s['mechanism']['scopes'])
        source['mechanism_passed']=s['mechanism']['passed']
        source['failed_job_count']=len(failures)
        obs=[]
        for op,values in per_op.items():
            assert len(values)==8
            q={k:mean_values([r[k]for r in values])for k in values[0]}
            operations.append(dict(**ident,op=op,**q))
            obs.append(q)
        sums={k:sum(q[k]for q in obs)if all(q[k]!=None for q in obs)else None for k in obs[0]}
        assert abs(sums['http_ms']-mean(w['total_http_ms']for w in s['workflows'][3:]))<1e-7
        rows.append(dict(**ident,**sums,estimator_binding_events=len(s['estimator_binding_evidence'])))
    assert total_requests==5280 and len(detail)==3840
    savecsv(out/'process.csv',rows)
    savecsv(out/'process-operations.csv',operations)
    savecsv(out/'requests-eval.csv',detail)
    def aggregate(items,cols):
        outrows=[]
        groups=collections.defaultdict(list)
        for r in items:groups[tuple(r[k]for k in cols)].append(r)
        for key,g in groups.items():
            assert sorted(r['repeat']for r in g)==[0,1,2]
            row=dict(zip(cols,key))
            for m in g[0]:
                if m in set(cols)|{'repeat','business_pid'}:continue
                vals=[r[m]for r in g]
                row[m]=mean_values(vals)
                if m in ('http_ms','server_processing_sum_ms','all_protocol_union_ms','ready','jobs','worker_errors'):
                    row[m+'_vector']=json.dumps(vals)
            outrows.append(row)
        return outrows
    agg=aggregate(rows,['app','stage','mode'])
    ops=aggregate(operations,['app','stage','mode','op'])
    savecsv(out/'operation-means.csv',ops);savecsv(out/'stages.csv',agg)
    by={(r['app'],r['mode'],r['stage']):r for r in agg}
    joint=[]
    for a in apps:
        for m in modes:
            e=by[a,m,'e2e'];b=by[a,m,'dbtime']
            joint.append(dict(app=a,mode=m,e2e_ms=e['http_ms'],e2e_vector=e['http_ms_vector'],off_speedup=by[a,'off','e2e']['http_ms']/e['http_ms'],
                    server_ms=b['server_processing_sum_ms'],server_vector=b['server_processing_sum_ms_vector'],
                    protocol_ms=b['all_protocol_union_ms'],protocol_vector=b['all_protocol_union_ms_vector'],
                    ready_e2e=e['ready'],ready_dbtime=b['ready'],fg_dbtime=b['foreground_exchanges'],bg_dbtime=b['background_exchanges'],
                    wait_e2e_ms=e['wait_ms'],jobs_e2e=e['jobs'],failed_e2e=e['worker_errors'],failed_dbtime=b['worker_errors'],
                    regions_e2e=e['regions'],binding_events_e2e=e['estimator_binding_events'],after_response_protocol_ms=b['protocol_after_response_ms']))
    savecsv(out/'results.csv',joint)
    write(out/'fold.json',dict(verified=True,plan=j.ref(D/'plan.json'),cells=96,source_files=len(plan['source']),requests=total_requests,evaluation_requests=len(detail),
            catalogs=catalogs,failed_by_stage_phase={str(k):v for k,v in fail_counts.items()},records=refs,results=joint))

if __name__=='__main__':collect(D/sys.argv[1])
