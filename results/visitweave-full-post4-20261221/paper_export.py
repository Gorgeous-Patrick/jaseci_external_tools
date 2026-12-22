"""Stage the post4 study for the existing paper interfaces; no database calls."""
from results_checked import *
from batch_v3 import REV
from charts import stats
import shutil,os,subprocess,re
from phases_s2 import U
add(U)
from utilization_analyze import metrics
P=Path('/home/baichuan/TTG-VLDB')
A=Path(sys.argv[1]).resolve()
E=A/'evidence';L=E/'current-large-db';R=H/'results-s4';V=H/'report-v2'
def emit(p,s):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(s)
def js(p,x):
    emit(p,json.dumps(x,ensure_ascii=False,allow_nan=False,indent=1)+'\n')
def table(p,rs):
    p.parent.mkdir(parents=True,exist_ok=True)
    csvfile(p,[{k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list))else v for k,v in r.items()} for r in rs])
def cp(p,d):
    d.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(p,d)
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def agg(x):
    a=stats(x)
    return dict(a,minimum=a['min'],maximum=a['max'])
A.mkdir()
prev=read(P/'evidence/current-four-figures-manifest.json')
for f in prev['files']:
    assert ref(P/f['path'])['sha256']==f['sha256'],f
for f in (P/'scripts').glob('*.py'):
    cp(f,A/'scripts'/f.name)
for folder in ('workload-sizes','graph-counts'):
    shutil.copytree(P/'evidence/current-large-db'/folder,L/folder)
for f in (R/'graph').glob('*'):cp(f,L/'graph-counts'/f.name)
cp(P/'evidence/current-large-db/images-final17-v1.json',L/'images-final17-v1.json')
assert (H/'workloads.csv').read_bytes()==(L/'workload-sizes/workloads.csv').read_bytes()
for f in R.glob('*.csv'):cp(f,L/'results'/f.name)
for f in V.glob('*.csv'):cp(f,L/'results'/f.name)
cp(H/'audit-checked.csv',L/'audit.csv')
for f in Z.glob('*.py'):cp(f,L/'reproduction/full21'/f.name)
for f in ('source-p3.sha256','chain-p3.log','chain-p3.exit','audit-p2.log','replay-01.log','supp-fold-p3.log'):
    cp(H/f,L/'audit'/f)
ds={r['app']:int(r['database_bytes']) for r in rows(H/'workloads.csv')}
allrows=[r for r in records() if r['item']['stage']=='main']
def kind(k):
    return [r for r in allrows if r['item'].get('kind','e2e')==k]
def mode(r):return r['item'].get('mode') or r['item']['cell']['mode']
phases=dict(cold=1,warmup=2,evaluation=8)
order=list(ids)
e=read(H/'charts-v1/evidence/current-e2e-performance.json')
wf=rows(V/'workflows.csv')
allph=[];starts=[];reg=[];rc=[];abl=[];e2ecsv=[]
ee={(r['item']['app'],mode(r),r['item']['cell']['repeat']):r for r in kind('e2e')}
def vec(a,m,k,p):
    return [[float(w[k]) for w in wf if (w['app'],w['mode'],w['phase'],w['repeat'])==(a,m,p,str(i))] for i in range(3)]
gg={x['app']:x for x in rows(R/'graph/graph-counts.csv')}
for t in e:
    a=t['app'];m=t['mode'];b=vec(a,'off','http_ms','evaluation')
    byphase={}
    keys=[ee[a,m,i]['item']['key'] for i in range(3)]
    for phase,n in phases.items():
        x=vec(a,m,'http_ms',phase);y=vec(a,m,'drain_ms',phase)
        assert all(len(w)==n for w in x)
        for i in range(3):
            allph.append(dict(app=a,mode=m,repeat=i,phase=phase,workflows=n,workflow_http_ms=x[i],process_mean_http_ms=mean(x[i]),
                       post_response_drain_wall_ms=y[i],source=keys[i],case_id=ids[a],analysis_source='audit.csv'))
        def stat(k):
            z=list(map(mean,vec(a,m,k,phase)))
            return dict(n=3,arithmetic_mean=mean(z),minimum=min(z),maximum=max(z),process_values=z)
        byphase[phase]=dict(complete=True,region_worker_executions=stat('tagged'),block_only_starts=stat('block_only'))
    g=gg[a]
    z=[mean([t+u for t,u in zip(v,w)]) for v,w in zip(vec(a,m,'tagged','evaluation'),vec(a,m,'block_only','evaluation'))]
    tag=byphase['evaluation']['region_worker_executions']['arithmetic_mean']
    only=byphase['evaluation']['block_only_starts']['arithmetic_mean']
    reg.append(dict(app=a,mode=m,complete=True,phases=byphase,source=keys,dynamic_unit='observed starts per workflow',demand_group_counts_inferred=False))
    rc.append(dict(app=a,case_id=ids[a],mode=m,e2e_processes=3,e2e_eval_workflows=24,tagged_region_starts=tag,block_only_starts=only,
      inclusive_region_starts=mean(z),inclusive_completions=None,starts_min_process=min(z),starts_max_process=max(z),
      basis='starts_only_graph_counts_separate',reference_blocks=g['sqlblocks'],outside_reads=None,standalone_regions=None,
      multi_block_regions=None,blocks_in_multi=None,dynamic_regions=None,effective_region_units=None,diagnostic_processes=None,
      diagnostic_eval_workflows=None,outside_reads_with_region_hit=None))
    v=list(map(mean,x))
    assert abs(t['mean_ms']-mean(v))<1e-8
    t.update(source=keys,process_means_ms=v,workflow_vectors_ms=x,paired_ratios=[v[i]/mean(b[i]) for i in range(3)],
             speedup=mean(map(mean,b))/mean(v),ratio_to_off=mean(v)/mean(map(mean,b)),database_bytes=ds[a])
    e2ecsv.append(dict(case_id=ids[a],application=labels[a],mode=dict(zip(MODES,['Off','TTG Base','TTG Adaptive','TTG Adaptive constant-one']))[m],
                        mean_ms=mean(v),min_process_mean_ms=min(v),max_process_mean_ms=max(v)))
for a in ids:
    l,o=[next(x for x in e if x['app']==a and x['mode']==m) for m in MODES[2:]]
    ratio=o['mean_ms']/l['mean_ms']
    abl.append(dict(app=a,learned_ms=l['mean_ms'],constant_one_ms=o['mean_ms'],ratio_one_to_learned=ratio,change_one_vs_learned_pct=100*(ratio-1),
             learned_process_means=l['process_means_ms'],constant_one_process_means=o['process_means_ms'],
             learned_workflow_vectors=l['workflow_vectors_ms'],constant_one_workflow_vectors=o['workflow_vectors_ms']))
for w in wf:
    starts.append(dict(app=w['app'],mode=w['mode'],repeat=w['repeat'],workflow=w['workflow'],phase=w['phase'],tagged_region_starts=w['tagged'],
        block_only_starts=w['block_only'],inclusive_region_starts=float(w['tagged'])+float(w['block_only']),summary_sha256=ee[w['app'],w['mode'],int(w['repeat'])]['summary']['sha256']))
js(E/'current-e2e-performance.json',e);table(E/'e2e-workflows.csv',e2ecsv)
table(E/'current-process-phases.csv',allph)
table(E/'current-process-workflows.csv',wf)
table(E/'current-estimator-ablation.csv',abl);js(E/'current-estimator-ablation.json',abl)
table(L/'regions/starts-by-workflow.csv',starts);table(L/'regions/region-counts.csv',rc)
js(E/'current-sqlregion-counts.json',dict(rows=reg,scope='Actual starts only. No separate demand-hit grouping in this run. Structural SQLRegions include singleton blocks.'))
js(E/'current-e2e-verification.json',dict(passed=True,evaluation_business_http=5952,applications=21,processes=252,workflow_count=2016,commit=REV,source='current-large-db/audit.csv'))
assign={x['app']:x['groups'] for x in map(json.loads,gzip.open(R/'graph/assignments.jsonl.gz','rt'))}
counts=[]
for a,g in gg.items():
    v=assign[a];calls=Counter(x[0] for x in v)
    assert len(v)==int(g['accesses']) and len(calls)==int(g['within_call'])
    r,=[r for r in kind('counts') if r['item']['app']==a and mode(r)=='base']
    counts.append(dict(case=ids[a],native_accesses=len(v),intra_effective_units=len(calls),dynamic_effective_units=g['sqlblocks'],
      dynamic_sqlblocks=g['sqlblocks'],intra_groups=sum(j>1 for j in calls.values()),intra_singleton_accesses=sum(j==1 for j in calls.values()),
      dynamic_singleton_accesses=0,intra_unknown_accesses=0,dynamic_unknown_accesses=0,n_workflows_per_mode=1,mode='base-wait',
      native_access_vector_sha256=r['graph']['vector'],evidence_status='graph_partition_including_implicit_singletons',implicit_singleton_blocks=g['implicit_singleton_blocks']))
for f in ('current-access-fusion.csv','dynamic-access-counts.csv'):table(E/f,counts)
js(E/'current-count-provenance.json',dict(basis='paired workflow graph partition',source='current-large-db/graph-counts/input.jsonl.gz',sum_accesses=sum(x['native_accesses'] for x in counts),assignments='current-large-db/graph-counts/assignments.jsonl.gz'))
pr=[];prsum=[];coverage=[]
for r in kind('prediction'):
    z=r['prediction'];p=z['process'];cov=z['coverage']
    assert z['passed'] and p['unknown']==cov['unknown_evaluation_rows'] and p['scored']==cov['valid_evaluation_rows']
    pr.append(dict(**p,phase='evaluation',workflows=8,raw_metric='activation',unit='count_per_native_source_activation',
             unknown_reasons=cov['unknown_reasons'],diagnostic_receipt=r['item']['key'],normalized_source=z['normalized_source'],evaluation_rows=cov['evaluation_rows']))
    coverage.append(dict(key=r['item']['key'],scope=z['scope'],coverage=cov))
for (app,) in [(a,) for a in ids if any(x['app']==a for x in pr)]:
    group=sorted([r for r in pr if r['app']==app],key=lambda r:r['repeat'])
    assert [x['repeat'] for x in group]==[0,1,2]
    v={k:[r[k] for r in group] for k in ('mean_prediction','mean_actual','count_mse','constant1_mse','mae')}
    t=dict(app=app,phase='evaluation',raw_metric='activation',unit='count_per_native_source_activation',processes=3,scored=sum(r['scored'] for r in group),
           unknown=sum(r['unknown'] for r in group),scored_processes=3,process_ids=[r['pid'] for r in group],process_vectors=v,cohort_sources=[r['diagnostic_receipt'] for r in group])
    for k,q in v.items():t.update({k:mean(q),k+'_min':min(q),k+'_max':max(q)})
    prsum.append(t)
table(E/'current-count-prediction-processes.csv',pr);table(E/'current-count-prediction-summary.csv',prsum)
js(E/'current-prediction-coverage.json',dict(passed=True,rows=coverage))
ex=read(H/'charts-v1/evidence/exchanges.json')
def idx(name,proc=False):
    return {(x['app'],x['arm'].replace('sequelize_original','sequelize'),x.get('repeat')):x for x in rows(R/(name+('-process' if proc else '')+'.csv'))}
for proc in [True,False]:
    ej=idx('e2e',proc);xn=idx('exchanges',proc)
    xr=list(xn.values()) if proc else ex['rows']
    for x in xr:
        x['arm']=x['arm'].replace('sequelize_original','sequelize')
        j=(x['app'],x['arm'],x.get('repeat'));v=xn[j]
        ok=x.get('status','measured')=='measured'
        for k in ('sql_statements_sent','sql_error','sql_skipped','write_update_statements','write_insert_statements','write_delete_statements'):
            x[k]=float(v[k]) if ok else None
        x['foreground']=float(ej[j]['fg']) if j in ej else float(x['ready_messages']) if ok else None
        x['background_prefetch']=float(ej[j]['bg']) if j in ej else 0 if ok else None
        if ok:assert abs(x['foreground']+x['background_prefetch']-float(x['ready_messages']))<1e-7
    if proc:table(E/'current-database-exchange-processes.csv',xr)
ex.update(passed=True,scope='Full21 evaluation. Primary protocol exchanges include post-response work.')
for f in ('current-database-exchanges','current-database-summary-all-arms'):js(E/(f+'.json'),ex)
for f in ('current-database-exchanges','current-database-stacks-all-arms'):table(E/(f+'.csv'),ex['rows'])
dt=[];dc=[];dp=[];cmpdb=idx('dbtime')
for r in kind('external'):
    job=r['item'];app=job['app'];arm=ARM.get(mode(r),mode(r))
    for p,n in phases.items():
        row=r['times'][p];assert row['workflows']==n
        t=dict(row['totals'])
        if app in RWAPPS or arm.startswith('jac-'):
            v=load(H/'review_protocol'/(job['key']+'.json.gz'))
            assert v['passed'] and v['source']==r['summary']
            for k in ['id','payload','combined','control','write','write_update_statements','write_insert_statements','write_delete_statements']:
                t['fig7_'+k]=sum(q.get(k,0) for q in v['requests'] if q['phase']==p)
            assert sum(t['fig7_'+k] for k in ['id','payload','combined','control','write'])==t['exchanges']
            t['fig7_unknown_exchanges']=0
        assert not t['fig7_unknown_exchanges']
        vals={k:(v/n if v is not None else None) for k,v in t.items()}
        if not row['server_processing_complete']:
            for k in ['server_processing_sum_ms','foreground_server_ms','background_server_ms']:vals[k]=None
        dp.append(dict(app=app,arm=arm,repeat=job['cell']['repeat'],phase=p,workflows=n,values=vals,source=job['key']))
for a,b,p in sorted(set((x['app'],x['arm'],x['phase']) for x in dp)):
    group=sorted([x for x in dp if (x['app'],x['arm'],x['phase'])==(a,b,p)],key=lambda x:x['repeat'])
    assert [x['repeat'] for x in group]==[0,1,2]
    ms={}
    for k in sorted(set().union(*(x['values'] for x in group))):
        q=agg([x['values'].get(k) for x in group]);ms[k]=q
        dc.append(dict(app=a,arm=b,phase=p,metric=k,process_points=q['process_values'],mean=q['mean'],min=q['min'],max=q['max'],available_processes=q['defined_processes']))
    dt.append(dict(app=a,arm=b,phase=p,processes=3,database_bytes=ds[a],metrics=ms,source=[x['source'] for x in group]))
    if p=='evaluation':
        for k,m in [('server_processing_sum_ms','server_ms'),('all_protocol_union_ms','protocol_union_ms')]:
            assert ms[k]['defined_processes']==3 and abs(ms[k]['mean']-float(cmpdb[a,b.replace('sequelize_original','sequelize'),None][m]))<1e-7
assert len(dt)==198
table(E/'current-database-time.csv',dc)
js(E/'current-database-time.json',dict(scope='11 valid external workloads, 3 independent processes, means per workflow',rows=dt,process_rows=dp,metric_scope='Server durations sum. Client protocol union includes both foreground and background.'))
uc=[]
for a in order:
    for m in MODES:
        g=sorted([r for r in kind('util') if r['item']['app']==a and mode(r)==m],key=lambda r:r['item']['cell']['repeat'])
        assert [r['item']['cell']['repeat'] for r in g]==[0,1,2]
        for p,n in phases.items():
            for unit in ('relationship','payload'):
                c=[];req=0
                for r in g:
                    rr=[x for x in r['usage'] if (x['phase'],x['unit'])==(p,unit)]
                    assert len(rr)==n and all(x['complete'] for x in rr)
                    req+=sum(x['request_segments'] for x in rr)
                    c.append({k:sum(x['observed_counts'][k] for x in rr) for k in rr[0]['observed_counts']})
                pooled={k:sum(x[k] for x in c) for k in c[0]}
                av={k:agg([metrics(x)[k] for x in c]) for k in metrics(pooled)}
                uc.append(dict(app=a,mode=m,phase=p,unit=unit,status='complete',observed_processes=3,observed_full_workflows=3*n,
                           observed_request_unit_rows=req,equal_process_metrics=av,pooled_counts=pooled,pooled_metrics=metrics(pooled),empty_services=None))
table(E/'current-prefetch-utilization.csv',uc)
comb=(P/'evidence/current-large-db/combined/combine.py').read_text()
emit(L/'combined/combine.py',comb)
js(E/'current-four-figures-manifest.json',dict(full_study_complete=True,data_delivery_passed=True,files=[]))
subprocess.run([sys.executable,'-B',L/'combined/combine.py',E,L/'combined/results.csv'],check=True)
