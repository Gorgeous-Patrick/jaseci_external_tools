"""Fold accepted captures only. Refuse incomplete coverage outside explicit progress view."""
from phases_s2 import H,Z,G,DEEP,RWAPPS,read,check,ref,write,add
import csv,json,gzip,sys,statistics,hashlib
from pathlib import Path
from collections import Counter,defaultdict
from statistics import mean
add(G)
import replay
MODES=['off','base','adaptive','adaptive-one']
ARM=dict(zip(MODES,['jac-off','jac-base-wait','jac-adaptive-wait','jac-adaptive-one-wait']))
ids=read(H/'case-ids.json')
labels={v['app']:v['label'] for v in csv.DictReader((H/'workloads.csv').open())}
def csvfile(path,rows):
    assert rows
    with path.open('x',newline='') as f:
        out=csv.DictWriter(f,list(dict.fromkeys(k for r in rows for k in r)),lineterminator='\n')
        out.writeheader();out.writerows(rows)
def load(path):
    return json.loads(gzip.decompress(path.read_bytes())) if path.suffix=='.gz' else read(path)
def records():
    for folder,glob in [('accepted','*.json'),('other-v2','*.json.gz')]:
        for p in sorted((H/folder).glob(glob)):
            r=load(p);c=r['item']
            if c['app']=='jdrive_rw' and c.get('kind')=='util':
                orig=r
                r=load(H/'usage-inline-v1'/p.name)
                assert r['complete'] and r['item']==c
                assert r['archive']!=orig['archive']
            a=check(r['archive'])
            assert r['passed'] and a['passed'] and a['verified_members']>0
            assert a['map_sha256']==a['restore_map']['sha256']
            assert ref(a['restore_map']['path'])==a['restore_map']
            yield r
def e2e(items):
    point=[];ops=[]
    for r in items:
        c=r['item'];app=c['app'];cell=c['cell'];mode=cell['mode']
        meta=dict(app=app,case_id=ids[app],mode=mode,arm=ARM[mode],repeat=cell['repeat'])
        ws=r['workflows'];assert [w['phase'] for w in ws]==['cold']+['warmup']*2+['evaluation']*8
        for i,w in enumerate(ws):
            for q in w['operations']:
                ctr=q['counts']
                ops.append(dict(meta,wf=i,phase=w['phase'],**{k:v for k,v in q.items() if k not in ['roles','counts']},
                        inclusive_starts=q['tagged']+q['block_only'],**ctr))
        ev=ws[3:]
        a=[q for w in ev for q in w['operations']]
        def val(k):return sum(q[k] for q in a)/8
        def cnt(k):return sum(q['counts'].get(k,0) for q in a)/8
        point.append(dict(meta,e2e_ms=mean(w['http_ms'] for w in ev),fg=val('fg'),bg=val('bg'),ready=val('fg')+val('bg'),
            sent=val('sent'),drain_ms=val('drain_ms'),tagged=val('tagged'),block_only=val('block_only'),
            inclusive_starts=val('tagged')+val('block_only'),cancelled=val('cancelled'),wait_ms=cnt('block_wait_ns')/1e6,
            wait_count=cnt('block_wait_count'),wait_ready=cnt('block_wait_ready'),wait_fallback=cnt('block_wait_fallback'),
            recursive_singleton_native=cnt('recursive_singleton_native')))
    rows=[]
    for app in ids:
        selected=[r for r in point if r['app']==app]
        if len(selected)!=12:continue
        assert len({(r['mode'],r['repeat']) for r in selected})==12
        off=mean(r['e2e_ms'] for r in selected if r['mode']=='off')
        for mode in MODES:
            p=sorted([r for r in selected if r['mode']==mode],key=lambda x:x['repeat'])
            assert [r['repeat'] for r in p]==[0,1,2]
            means={k:mean(r[k] for r in p) for k in list(p[0])[5:]}
            times=[r['e2e_ms'] for r in p]
            rows.append(dict(app=app,case_id=ids[app],mode=mode,arm=ARM[mode],**means,min_ms=min(times),max_ms=max(times),speedup=off/mean(times)))
    return rows,point,ops
def structure(pairs,target):
    from check_vectors import verified_pairs
    exact=verified_pairs()
    target.mkdir()
    write(target/'additional-probes.json',exact)
    with gzip.open(target/'input.jsonl.gz','xt') as f:
        for app in ids:
            a,b=(pairs[app,m] for m in ['off','base'])
            assert a['plan']==b['plan']
            if a['vector']!=b['vector']:
                assert exact[app]['vectors']==[a['vector'],b['vector']]
                assert exact[app]['traces']==[a['source']['trace'],b['source']['trace']]
            if a['vector']:
                assert [[t[0],*t[2:]] for t in a['seq']]==[[t[0],*t[2:]] for t in b['seq']]
            else:assert a['seq']==b['seq'] and app in ('typo3_menu','contao_navigation')
            print(json.dumps(dict(app=app,label=labels[app],case_id=ids[app],off=a['source'],base=b['source'],
                       catalog=b['catalog'],plan=b['plan'],events=[x[:5] for x in b['seq']])),file=f)
    replay.main(target,True)
    replay.main(target,False)
def avg(records):
    return {k:mean(r[k] for r in records) if all(r.get(k)!=None for r in records) else None for k in dict.fromkeys(k for r in records for k in r)}
def group3(rows,keys):
    by=defaultdict(list)
    for r in rows:by[tuple(r[k] for k in keys)].append(r)
    out=[]
    for ident,rr in by.items():
        assert sorted(r['repeat'] for r in rr)==[0,1,2],ident
        out.append(dict(**dict(zip(keys,ident)),**avg([{k:v for k,v in r.items() if k not in keys+['repeat']} for r in rr])))
    return out
def stack(x):
    assert x['passed']
    cnt=Counter()
    assert len({q['workflow'] for q in x['requests'] if q['phase']=='evaluation'})==8
    for q in x['requests']:
        if q['phase']=='evaluation':
            for k in ['id','payload','combined','control','write','ready_messages','sql_statements_sent','sql_error','sql_skipped','write_update_statements','write_insert_statements','write_delete_statements']:
                cnt[k]+=q.get(k,0)
    return {k:v/8 for k,v in cnt.items()}
def verify_stack(m):
    assert abs(sum(m[k] for k in ('id','payload','combined','control','write'))-m['ready_messages'])<1e-8
def fold(out):
    out.mkdir()
    items=list(records())
    assert len(items)==1025 and len({x['item']['key'] for x in items})==1025
    main=[x for x in items if x['item']['stage']=='main']
    assert len(main)==789
    e,proc,ops=e2e([x for x in main if x['item'].get('kind','e2e')=='e2e'])
    assert len(e)==84 and len(proc)==252
    csvfile(out/'e2e.csv',e);csvfile(out/'e2e-process.csv',proc);csvfile(out/'operations.csv',ops)
    graphs={};pred=[];util=[];db=[];ex=[];usage_wf=[]
    for r in main:
        job=r['item'];k=job.get('kind','e2e');app=job['app'];cell=job['cell'];repeat=cell['repeat'];mode=job.get('mode',cell.get('mode'))
        if k=='counts':graphs[app,mode]=r['graph']
        if k=='prediction':
            p=r['prediction']['process']
            pred.append(dict(app=app,repeat=repeat,**{a:p[a] for a in ['count_mse','constant1_mse','mean_prediction','mean_actual','scored','unknown','mae']}))
        if k=='util':
            for unit in ['relationship','payload']:
                rows=[a for a in r['usage'] if a['phase']=='evaluation' and a['unit']==unit];assert len(rows)==8
                complete=all(a['complete'] for a in rows)
                c=Counter()
                for i,a in enumerate(rows):
                    c.update(a['observed_counts'])
                    usage_wf.append(dict(app=app,arm=ARM[mode],unit=unit,repeat=repeat,eval_index=i,complete=int(a['complete']),**a['observed_counts']))
                assert c['U']<=c['intersection']<=min(c['P'],c['D'])
                assert c['P_minus_U']==c['P']-c['U']
                def ratio(num,den):return c[num]/c[den] if complete and c[den] else None
                util.append(dict(app=app,arm=ARM[mode],unit=unit,repeat=repeat,complete=int(complete),**{key:c[key] if complete else None for key in ['P','D','U','intersection','P_minus_U']},
                    accuracy=ratio('intersection','P'),coverage=ratio('intersection','D'),effective=ratio('U','D'),overfetch_fraction=ratio('P_minus_U','P')))
        if k=='external':
            row=r['times']['evaluation'];t=row['totals'];assert row['workflows']==8
            meta=dict(app=app,arm=ARM.get(mode,mode),repeat=repeat)
            db.append(dict(meta,protocol_union_ms=t['all_protocol_union_ms']/8,server_ms=t['server_processing_sum_ms']/8 if row['server_processing_complete'] else None,
                           missing_durations=t['server_missing_execute_durations'],after_ms=t['protocol_after_response_ms']/8,
                           **{k:t[k]/8 for k in ('foreground_exchanges','background_exchanges','protocol_overlap_ms','prefetch_wait_ms','drain_control_ms','sql_completed','sql_error','sql_skipped')}))
            if app in RWAPPS or meta['arm'].startswith('jac-'):
                v=load(H/'review_protocol'/(job['key']+'.json.gz'))
                assert v['source']==r['summary'] and v['archive']==r['archive']
                s=stack(v)
                assert s['ready_messages']==t['exchanges']/8 and s['sql_statements_sent']==t['sql_sent']/8
                if not meta['arm'].startswith('jac-'):ex.append(dict(meta,**s))
            else:
                assert not t['fig7_unknown_exchanges']
                if not meta['arm'].startswith('jac-'):
                    ex.append(dict(meta,ready_messages=t['exchanges']/8,sql_statements_sent=t['sql_sent']/8,sql_error=t['sql_error']/8,sql_skipped=t['sql_skipped']/8,
                               **{m:t.get('fig7_'+m,0)/8 for m in ['id','payload','combined','control','write','write_update_statements','write_insert_statements','write_delete_statements']}))
        if k=='deep-js':ex.append(dict(app=app,arm='sequelize_original',repeat=repeat,**stack(r['exchanges'])))
        if k=='e2e':
            v=load(H/('deep_protocol' if app in DEEP else 'review_protocol')/(job['key']+'.json.gz'))
            assert v['source']==r['summary'] and v['archive']==r['archive']
            z=stack(v)
            p,=[p for p in proc if (p['app'],p['mode'],p['repeat'])==(app,mode,repeat)]
            assert (p['ready'],p['sent'])==(z['ready_messages'],z['sql_statements_sent'])
            ex.append(dict(app=app,arm=ARM[mode],repeat=repeat,**z))
    assert len(graphs)==42 and len(pred)==15 and len(db)==198 and len(util)==504 and len(ex)==348
    structure(graphs,out/'graph')
    csvfile(out/'usage-eval-workflows.csv',usage_wf)
    for x in ex:verify_stack(x)
    for name,rows,keys in [('prediction',pred,['app']),('dbtime',db,['app','arm']),('exchanges',ex,['app','arm']),('usage',util,['app','arm','unit'])]:
        csvfile(out/(name+'-process.csv'),rows)
        table=group3(rows,keys)
        if name=='usage':
            for t in table:
                rr=[r for r in rows if all(r[k]==t[k] for k in keys)]
                t['complete_processes']=sum(r['complete'] for r in rr)
                t['complete']=int(t['complete_processes']==3)
                for k in ('accuracy','coverage','effective','overfetch_fraction'):
                    values=[r[k] for r in rr if r[k]!=None]
                    t[k+'_defined_processes']=len(values)
                    t[k]=mean(values) if values and t['complete'] else None
        if name=='exchanges':
            for x in table:x['status']='measured'
            table.extend(dict(app=a,arm='reformulator',status='semantic_invalid') for a in DEEP)
        csvfile(out/(name+'.csv'),table)
    write(out/'complete.json',dict(passed=True,main=len(main),pilots=len(items)-len(main),archives=[x['archive'] for x in items],results=[ref(p) for p in out.rglob('*') if p.is_file()]))
if __name__=='__main__':
    if sys.argv[1]=='status':
        allrows=[load(p) for p in (H/'accepted').glob('*-main-*.json')]
        for r in e2e(allrows)[0]:print(r['app'],r['mode'],round(r['e2e_ms'],2),round(r['speedup'],2))
    else:fold(Path(sys.argv[1]))
