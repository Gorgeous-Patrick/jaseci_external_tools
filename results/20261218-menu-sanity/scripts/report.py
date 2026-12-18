"""Summarize only accepted, hash-bound test processes. No pilot timings."""
from pathlib import Path
import csv, json, hashlib, statistics as st
from collections import defaultdict
import sys

folder = Path(__file__).resolve().parent
D = folder.parents[1]/'project-notes/measurements'/folder.name
apps = ['typo3_menu','contao_navigation','jdrive','watershed','openfga_check']
modes = ['off','base','adaptive','adaptive-one']
tags = ['before','trial2']
business={'typo3_menu':{'TypoMenuRead','TypoMenuVisit'},
          'contao_navigation':{'ContaoNavigation','NavigationVisit'},
          'jdrive':{'VisibleFolderTree'},'watershed':{'FlowAudit'},
          'openfga_check':{'PermissionCheck','PermissionVisit'}}
read = lambda p: json.loads(Path(p).read_bytes())
def fetch(ref):
    path = Path(ref['path'])
    b = path.read_bytes()
    assert hashlib.sha256(b).hexdigest()==ref['sha256'],path
    return json.loads(b)

def dump(path,rows):
    with path.open('x') as f:
        out=csv.DictWriter(f,list(rows[0]))
        out.writeheader()
        out.writerows(rows)

def records(event):
    s=fetch(event['summary'])
    assert s['passed'] and s['native_and_physical_oracles_passed'] and not s['cleanup_errors']
    assert all(code==0 for pid,code in event['children'])
    ident=s['cell']
    app=ident['app']
    catalog=fetch(s['catalog'])
    walkers=[w for w in catalog['walkers'] if w['walker'] in business[app]]
    block_templates=sum(len(w['blocks']) for w in walkers)
    region_templates=sum(len(w['regions']) for w in walkers)
    e=fetch(s['block_evidence'])
    metrics={x['request']:x for x in s['business_request_metrics']}
    assert len(metrics)==sum(len(w['business_requests'])for w in s['workflows'])
    jobs=defaultdict(list)
    for job in e['job_events']:
        if job.get('phase')=='started':
            jobs[job['origin_request_id']].append(job['native_event'])
    assert set(jobs)<=set(metrics)
    scopes=defaultdict(list)
    for scope in s['mechanism']['scopes']:
        scopes[scope['request_id']].append(scope)
    assert [w['phase'] for w in s['workflows']]==['cold','warmup','warmup']+3*['evaluation']
    for w in s['workflows']:
        assert abs(w['total_http_ms']-sum(q['http_ms'] for q in w['business_requests']))<1e-5
        for q in w['business_requests']:
            request=q['request_id']
            m=metrics[request]
            assert q['business_oracle_passed'] and q['post_response_drain']['pending']==0
            assert w['phase']==m['regime']
            assert abs(q['http_ms']-m['HTTP_ms'])<1e-5
            group=scopes[request]
            def total(name):return sum(o['counts'].get(name,0) for o in group)
            traces=[t for o in group for t in o.get('region_traces',[]) or []]
            region=[j for j in jobs[request] if j.get('sql_region_instance_id')]
            assert len({j['sql_region_instance_id'] for j in region})==len(region)
            if s['mode']=='adaptive-one':
                assert all(not j.get('depth_means') for j in region)
            yield dict(app=app,version=event['tag'],mode=s['mode'],repeat=ident['repeat'],pid=s['business_pid'],
                phase=w['phase'],workflow=w['index'],request=request,operation=q['operation_id'],
                http_ms=q['http_ms'],ready=m['actual_Ready_cycles'],sql=m['SQL_observed_sent'],
                wait_ms=total('block_wait_ns')/1e6,drain_ms=q['post_response_drain_wall_ms'],
                jobs=len(jobs[request]),regions=len(region),conditional_base_native=total('conditional_base_native'),
                block_jobs=sum(bool(j.get('sql_block_instance_id')) for j in jobs[request]),
                paths=total('published_paths'),payloads=total('published_payloads'),wait_ready=total('block_wait_ready'),
                fallback=total('block_wait_fallback'),declines=total('native_declines'),worker_errors=total('worker_errors'),
                activations=sum(t.get('activations',0) for t in traces),site_executions=sum(t.get('native_site_executions',0) for t in traces),
                censored=sum(bool(t.get('censored')) for t in traces),
                block_templates=block_templates,region_templates=region_templates,
                coefficients=json.dumps([{k:j[k] for k in ('visit_means','visit_samples','depth_means','depth_samples') if k in j} for j in region]),
                summary_sha256=event['summary']['sha256'])

fields='http_ms ready sql wait_ms drain_ms jobs regions conditional_base_native block_jobs paths payloads wait_ready fallback declines worker_errors activations site_executions censored'.split()
def grouped(rows,keys):
    index=defaultdict(list)
    for row in rows:index[tuple(row[k] for k in keys)].append(row)
    for key,part in sorted(index.items()):
        yield dict(zip(keys,key)),part

def stats(rows,op=False):
    keys=['app','version','mode']+(['operation'] if op else [])
    processes=[]
    for k,part in grouped(rows,keys+['repeat','pid']):
        assert set(x['workflow']for x in part)=={3,4,5}
        processes.append(dict(**k,**{f:sum(x[f] for x in part)/3 for f in fields}))
    summary=[]
    for k,part in grouped(processes,keys):
        assert [p['repeat']for p in part]==[0,1,2] and len(set(p['pid'] for p in part))==3
        summary.append(dict(**k,**{f:st.mean(p[f]for p in part) for f in fields},
                     **{'ms_r'+str(p['repeat']):p['http_ms']for p in part}))
    for row in summary:
        def find(mode,version):
            return next(r for r in summary if r['app']==row['app'] and r.get('operation')==row.get('operation')
                    and r['version']==version and r['mode']==mode)
        row['off_over_mode']=find('off',row['version'])['http_ms']/row['http_ms']
        row['vs_old_pct']=100*(row['http_ms']/find(row['mode'],'before')['http_ms']-1)
    return processes,summary

def main():
    events=[json.loads(l)for l in (D/'events.jsonl').read_text().splitlines()]
    selected=[e for e in events if e.get('accepted','').startswith('formal-cell-test-')]
    assert len(selected)==102
    run=[e for e in events if e['pid']==selected[-1]['pid']]
    assert run[-1]['finished'] and run[-2]['stopped']['pg_status']==3 and not run[-2]['stopped']['pidfile_exists']
    assert all(e['pid']==run[0]['pid']for e in selected)
    expected={(t,f'formal-cell-test-{i}-{rep}-{m}')for i in range(5)for t in tags for rep in range(3)for m in modes[:4 if i<2 else 3]}
    assert {(e['tag'],e['accepted'])for e in selected}==expected
    rows=[row for e in selected for row in records(e)]
    assert len(rows)==6*(24*10+18*8)
    ev=[x for x in rows if x['phase']=='evaluation']
    proc,summary=stats(ev)
    _,ops=stats(ev,True)
    dest=D/sys.argv[1];dest.mkdir()
    for name,data in [('requests',rows),('processes',proc),('per_op',ops),('results',summary)]:
        dump(dest/(name+'.csv'),data)
    print('HTTP',len(rows),'eval',len(ev),'worker_errors',sum(x['worker_errors']for x in rows))
    for s in summary:
        print(s['app'],s['version'],s['mode'],*(round(s[k],2) for k in ('http_ms','off_over_mode','vs_old_pct','ready','regions','paths')))
if __name__=='__main__':main()
