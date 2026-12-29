"""Consume only closed and verified cells. No original timings are recomputed from logs."""
from db import E,read,write,cap,j,names,s
from pathlib import Path
from collections import Counter,defaultdict
import sys,json,csv,gzip,hashlib,math,statistics as stat
def blob(r):
    p=Path(r['path'])
    b=p.read_bytes() if p.exists() else gzip.decompress(Path(str(p)+'.gz').read_bytes())
    assert hashlib.sha256(b).hexdigest()==r['sha256'],p
    return b
def obj(r):return json.loads(blob(r))
def lines(r):return [json.loads(x) for x in gzip.decompress(blob(r)).splitlines()]
def export(p,rows):
    assert rows
    with p.open('x') as f:
        t=csv.DictWriter(f,list(rows[0]))
        t.writeheader();t.writerows(rows)
def mean(values):
    x=list(values)
    return stat.mean(x) if x and None not in x else None
def group(rows,*keys):
    data=defaultdict(list)
    for row in rows:data[tuple(row[k] for k in keys)].append(row)
    for k,g in data.items():yield dict(zip(keys,k)),g
def aggregate(rows,extra,metrics):
    for key,g in group(rows,'app','mode',*extra):
        assert sorted(r['repeat']for r in g)==[0,1,2]
        assert len({r['pid']for r in g})==3
        row=dict(key,n=3)
        for m in metrics:
            v=[r[m] for r in sorted(g,key=lambda x:x['repeat'])]
            row[m]=mean(v)
            if m in ['http_ms','server_processing_sum_ms','all_protocol_union_ms','count_mse','constant1_mse']:
                row[m+'_min']=min(v);row[m+'_max']=max(v)
        yield row
def http(summary,identity):
    jobs=defaultdict(list)
    for x in obj(summary['block_evidence'])['job_events']:
        if x['phase']=='started':jobs[x['origin_request_id']].append(x['native_event'])
    metrics={m['request']:m for m in summary['business_request_metrics']}
    requests=[]
    for w in summary['workflows']:
        for q in w['business_requests']:
            rid=q['request_id']
            m=metrics[rid];assert abs(m['HTTP_ms']-q['http_ms'])<1e-5
            assert q['post_response_drain']['pending']==0
            scopes=[x for x in summary['mechanism']['scopes'] if x['request_id']==rid]
            total=lambda key:sum(x['counts'].get(key,0)for x in scopes)
            traces=[t for x in scopes for t in x.get('region_traces',[]) or []]
            ids=[x['sql_region_instance_id']for x in jobs[rid] if x.get('sql_region_instance_id')]
            assert len(set(ids))==len(ids)
            requests.append(dict(identity,workflow=w['index'],phase=w['phase'],operation=q['operation_id'],
                http_ms=q['http_ms'],ready=m['actual_Ready_cycles'],sent=m['SQL_observed_sent'],
                wait_ms=total('block_wait_ns')/1e6,drain_ms=q['post_response_drain_wall_ms'],regions=len(ids),
                jobs=len(jobs[rid]),fallback=total('block_wait_fallback'),errors=total('worker_errors'),
                base_native=total('conditional_base_native'),activation=sum(t['activations']for t in traces),
                site_executions=sum(t['native_site_executions']for t in traces),censored=sum(int(t['censored'])for t in traces),
                published_paths=total('published_paths'),published_payloads=total('published_payloads'),
                coefficients=json.dumps([x.get('visit_means') for x in jobs[rid] if x.get('sql_region_instance_id')])))
    assert len(requests)==55
    return requests
def demand(summary,proof):
    app=summary['cell']['app']
    desc=[b['descriptor'] for w in obj(summary['catalog'])['walkers'] if w['walker'] in ['NavigationVisit','TypoMenuVisit'] for b in w['blocks']]
    assert len(desc)==1 and desc[0]['kind']=='finite' and len(desc[0]['members'])==1
    site=desc[0]['members'][0]['line']
    other={'typo3_menu':{29,46},'contao_navigation':{37}}[app]
    events=defaultdict(list)
    for line in blob(proof).splitlines():
        e=json.loads(line);assert e['pid']==summary['business_pid']
        assert e['site'][2] in {site}|other and len(e['origin_ids'])==e['origins']
        del e['pid'];events[e.pop('request')].append(e)
    assert len(events)==5
    for req in summary['workflows'][0]['business_requests']:
        active=events[req['request_id']]
        members=[e for e in active if e['site'][2]==site]
        origins=[e['origin_ids'][0] for e in members]
        assert all(e['origins']==1 for e in members) and len(set(origins))==len(origins)
        yield (dict(app=app,operation=req['operation_id'],access=len(active),intra_effective=len(active),
            block_template=1,demanded_block_instances=len(members),outside=len(active)-len(members),
            effective_units=len(active),sites=json.dumps(Counter(e['site'][2] for e in active),sort_keys=True)),active)
def main(batch,out):
    out.mkdir()
    final=read(E/batch/'final.json');plan=obj(final['plan'])
    assert final['passed'] and len(plan['schedule'])==len(final['accepted'])==124
    tables=defaultdict(list);by_app={};js={};seen=set()
    for idx,item in enumerate(final['accepted']):
        receipt=obj(item['receipt']);row=receipt['row'];assert row==plan['schedule'][idx]
        assert item['exit']==0 and receipt['passed'] and all(x[1]==0 for x in receipt['children'])
        assert receipt['status']['pg_status']==3 and not receipt['status']['pidfile_exists']
        assert len(receipt['verification'])==2 and all(x['selected_exact']for x in receipt['verification'])
        raw=obj(receipt['summary'])
        assert raw['passed'] and not raw['cleanup_errors'] and raw['native_and_physical_oracles_passed']
        mode=row['mode'];kind=row['kind'];app=raw['cell']['app']
        ident=dict(app=app,mode=mode,repeat=row['repeat'],pid=raw['business_pid'])
        assert ident['pid'] not in seen;seen.add(ident['pid'])
        assert len(raw['workflows'])==sum(row['counts'].values())
        tables['audit'].append(dict(ident,kind=kind,stage=row['stage'],seconds=item['wall'],index=idx,
            requests=len(raw['workflows'])*5,summary=receipt['summary']['sha256'],receipt=item['receipt']['sha256'],storage=item['storage']['sha256']))
        if kind=='external' and mode in ('sequelize_original','reformulator'):
            js[app,row['stage'],mode,row['repeat']]=[(q['operation_id'],[x['sql'] for x in q['server_record']['queries']],obj(q['raw_response'])) for w in raw['workflows']for q in w['business_requests']]
        if row['stage']!='main':continue
        if kind=='e2e':
            rows=http(raw,ident);tables['http_requests'].extend(rows)
            fields='http_ms ready sent wait_ms drain_ms regions jobs fallback errors base_native activation site_executions censored published_paths published_payloads'.split()
            point={k:sum(x[k] for x in rows if x['phase']=='evaluation')/8 for k in fields}
            assert abs(point['http_ms']-mean(w['total_http_ms'] for w in raw['workflows'][3:]))<1e-5
            tables['e2e_processes'].append(dict(ident,**point))
        if kind=='external':
            a=obj(receipt['analysis'])
            assert a['passed'] and a['server_processing_complete'] and not a['sql_error'] and not a['sql_skipped']
            dbfields='server_processing_sum_ms all_protocol_union_ms foreground_server_ms background_server_ms foreground_protocol_ms background_protocol_ms protocol_overlap_ms protocol_after_response_ms exchanges foreground_exchanges background_exchanges sql_executions native_block_wait_ms fig7_unknown_exchanges fig7_id fig7_payload fig7_combined fig7_control'.split()
            workflows=lines(a['outputs']['workflows'])
            assert len(workflows)==11 and a['requests']==55
            for w in workflows:
                tables['db_workflows'].append(dict(ident,phase=w['phase'],workflow=w['workflow_index'],**{k:w[k]for k in dbfields}))
                assert w['fig7_unknown_exchanges']==0 and w['exchanges']==sum(w['fig7_'+f]for f in ['id','payload','combined','control'])
            dbp={k:mean(w[k]for w in workflows[3:]) for k in dbfields}
            assert all(math.isclose(dbp[k],a['phases']['evaluation']['mean_per_workflow'][k]) for k in dbfields)
            tables['db_processes'].append(dict(ident,**dbp))
        if kind=='prediction':
            point=receipt['prediction']
            norm=obj(point['normalized_source'])
            tables['prediction_processes'].append(dict(point['process'],mode=mode,missing=point['coverage']['unknown_evaluation_rows']))
            for k,rows in group([r for r in norm['observations'] if r['phase']=='evaluation'],'operation'):
                valid=[r for r in rows if r['actual'] is not None and r['prediction'] is not None]
                tables['prediction_by_request'].append(dict(ident,**k,valid=len(valid),missing=len(rows)-len(valid),
                    learned=mean((r['prediction']-r['actual'])**2 for r in valid),one=mean((1-r['actual'])**2 for r in valid)))
        if kind=='count':by_app[app,mode]=list(demand(raw,receipt['probe']))
        if kind=='util':
            u=obj(receipt['utilization'])
            assert len(u['business_workflows'])==22
            for x in u['processes']:
                if x['phase']!='evaluation':continue
                c=x['counts'];m=x['metrics']
                assert x['complete'] and x['workflows']==40
                assert m['overfetch']==c['P_minus_U']
                tables['util_processes'].append(dict(ident,unit=x['unit'],**{k:v/8 for k,v in c.items()},**dict(m,overfetch=m['overfetch']/8)))
    for app in [x['app']for x in s.cases]:
        assert by_app[app,'off']==by_app[app,'base']
        for a,vector in by_app[app,'base']:
            actual=[r for r in tables['http_requests'] if r['app']==app and r['mode']=='adaptive' and r['operation']==a['operation']]
            assert len(actual)==33 and all(not r['censored'] and r['site_executions']==a['demanded_block_instances']for r in actual)
            a.update(adaptive_regions=mean(r['regions']for r in actual if r['phase']=='evaluation'))
            tables['counts'].append(a)
        for stage,n in [('pilot',1),('main',3)]:
            for r in range(n):assert js[app,stage,'sequelize_original',r]==js[app,stage,'reformulator',r]
    for table,keys,metrics,n in [('e2e',[],fields,8),('db',[],dbfields,12),('prediction',[],
        ['count_mse','constant1_mse','mae','mean_prediction','mean_actual','scored','missing'],2),
        ('util',['unit'],'P D U intersection P_minus_U P_minus_D covered_but_not_used prefetch_accuracy prefetch_coverage effective_utilization overfetch'.split(),16)]:
        tables[table]=list(aggregate(tables[table+'_processes'],keys,metrics));assert len(tables[table])==n
    for t,records in tables.items():export(out/(t+'.csv'),records)
    write(out/'manifest.json',dict(files={p.name:j.ref(p)['sha256'] for p in out.glob('*.csv')},accepted=len(seen),
        passed=True,main=94,pilot=30,http=sum(r['requests'] for r in tables['audit']),plan=final['plan']['sha256'],
        final=j.ref(E/batch/'final.json')['sha256'],driver=j.ref(__file__)['sha256']))
if __name__=='__main__':main(sys.argv[1],E/sys.argv[2])
