"""Reconcile categories, process and job totals, and known missing PG durations."""
import csv, json, sys, math
from collections import Counter, defaultdict
from study import D, read
from fold import savecsv

def verify(d):
    def rows(filename):
        with (d/filename).open() as f:return list(csv.DictReader(f))
    summary=read(d/'fold.json')
    assert len(summary['records'])==96 and summary['evaluation_requests']==3840
    assert summary['requests']==5280 and summary['verified']
    assert not any(x['region_jobs_started'] or x['region_trace_count'] or x['coefficient_events'] for x in summary['records'])
    w=defaultdict(Counter)
    for r in rows('wire-classes.csv'):
        if r['op']!='ALL':continue
        assert r['category'] in ('control','id','payload')
        w[r['app'],r['mode']][r['category']]+=int(r['observations'])
    workers={(r['app'],r['mode']):r for r in rows('worker-mean.csv') if r['op']=='ALL'}
    bysite=defaultdict(Counter)
    for r in rows('site-jobs.csv'):
        if r['op']=='ALL':
            bysite[r['app'],r['mode']][r['job_sql']]+=int(r['observations'])
    detail=rows('requests-eval.csv')
    missing=[r for r in detail if r['server_missing_execute_durations'] not in ('','0')]
    assert len(missing)==2
    assert all(r['app']=='woocommerce_variations' and r['op']=='sold_out' and int(r['handled_snapshot_cancellations'])==1 for r in missing)
    assert all(int(r['threads'])<=1 for r in rows('worker-proof.csv'))
    out=[]
    for r in summary['results']:
        a,m=r['app'],r['mode']
        x=w[a,m]; base=w[a,'off']
        assert all(x[k]==base[k] for k in ['id','payload'])
        assert math.isclose(sum(x.values())/24,r['ready_dbtime'])
        t=workers[a,m];y=bysite[a,m]
        for key,source in [('data','data_jobs'),('no_sql','zero_exchange_jobs'),('control_only','only_control_jobs')]:
            assert math.isclose(y[key]/24,float(t[source]))
        assert float(t['bg'])==r['bg_dbtime'] and float(t['fg'])==r['fg_dbtime']
        assert math.isclose(float(t['control']),sum(int(z['observations']) for z in rows('wire-classes.csv') if z['app']==a and z['mode']==m and z['op']=='ALL' and z['role']=='background_prefetch' and z['category']=='control')/24)
        assert (r['server_ms'] is None)==any(z['app']==a and z['mode']==m for z in missing)
        out.append(dict(app=a,mode=m,e2e_change_pct=100*(1/r['off_speedup']-1),id=x['id']/24,payload=x['payload']/24,
                        control=x['control']/24,extra_control=(x['control']-base['control'])/24,
                        fg_saved=sum(base.values())/24-r['fg_dbtime'],bg=r['bg_dbtime'],net_added=r['ready_dbtime']-sum(base.values())/24,
                        data_jobs=y['data']/24,control_only_jobs=y['control_only']/24,no_sql_jobs=y['no_sql']/24))
    savecsv(d/'exchange-balance.csv',out)
    print('Verified',len(out),'arms. Missing executions:',[(z['mode'],z['request_id']) for z in missing])

if __name__=='__main__':verify(D/sys.argv[1])
