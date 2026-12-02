"""One selected TPC-H case, accepted export + saved audit derivatives/metrics ONLY."""
import argparse,csv,hashlib,json,statistics,shutil
from collections import Counter
from pathlib import Path
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1];E=ROOT/'project-notes/measurements/ttg-deep-remote-20261202'
REVIEW=ROOT/'project-notes/measurements/ttg-deep-remote-review-20261202'
EXPORT=ROOT/'project-notes/measurements/ttg-deep-report-20261202/global-export-v1/results.json'
MODES=('off','conservative','four_removed')
def ref(p):p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def read(p):return json.loads(Path(p).read_text())
def checked(r):assert ref(r['path'])=={k:r[k]for k in('path','sha256')};return Path(r['path'])
def role_projection(p,fps,role):
    r=p['roles'][role];kinds=Counter()
    for f in fps:
        if f['role']==role:kinds[f['kind']]+=f['statements_sent']
    assert sum(kinds.values())==r['sql_statements_sent']
    return dict(SQL_SENT=r['sql_statements_sent'],data=kinds['data'],control=kinds['control'],other=kinds['other'],Ready=r['wait_cycles'],batch_API=r['batch_API_exchanges'],purpose=r['purpose_statement_counts'])
def run(output):
    output=Path(output).resolve();assert output.is_relative_to(E)and not output.exists();output.mkdir(parents=True)
    export=read(EXPORT);cells={}
    for c in export['cells']:
        if c['case_key'].startswith('tpch-')and c['status']=='complete':cells.setdefault(c['case_key'],{})[c['variant']]=c
    ranking=sorted([(v['conservative']['metrics']['HTTP_response_sum_ms']['median']/v['off']['metrics']['HTTP_response_sum_ms']['median'],k)for k,v in cells.items()],reverse=True)
    ratio,key=ranking[0];assert len(ranking)==22 and key=='tpch-Q8-sf001'
    audit_path=REVIEW/'primary756-raw-audit-v1/raw-pass-complete.json';audit=read(audit_path);assert audit['passed']and audit['heavy_IO_complete']
    derivative_refs={(r['identity']['case_key'],r['identity']['variant'],r['identity']['phase'],r['identity']['repeat']):r for r in audit['cases']}
    rows=[];fingerprints={};representative=None
    for mode in MODES:
        c=cells[key][mode];assert c['n']==5
        for repeat in range(5):
            r=derivative_refs[key,mode,'measured',repeat];d=read(checked(r));p=d['primary'];m=read(checked(d['metrics']))
            assert p==m['primary']and p['HTTP_requests']==1 and p['HTTP_sum_ms']==c['metrics']['HTTP_response_sum_ms']['values'][repeat]
            assert p['statements_error']==p['statements_skipped']==0 and p['statements_completed']==p['sql_statements_sent']
            workflow=[q for q in d['request_metrics']if q['phase']=='workflow'];assert len(workflow)==1
            keys={(str(q['server_generation']),q['request'])for q in workflow}
            jobs=[j for j in m['worker_jobs']if(str(j['server_generation']),j['origin_request_id'])in keys]
            job_counts=dict(Counter(j['phase']for j in jobs));assert job_counts==d['job_counts'],'Prove all-observed derivative job counts coincide with business scope for this case'
            native=Counter()
            for e in m['native_outcomes']:
                if(str(e['server_generation']),e['origin_request_id'])in keys:native.update(e['summary']['fusion'].get('background_sql',{}))
            fg=role_projection(p,d['SQL_fingerprints'],'foreground');bg=role_projection(p,d['SQL_fingerprints'],'background_prefetch')
            assert fg['SQL_SENT']+bg['SQL_SENT']==p['sql_statements_sent']and fg['Ready']+bg['Ready']==p['wait_cycles']
            assert fg['purpose']['ordinary_path']==939 and fg['purpose']['payload']==942
            fingerprints[mode,repeat]=Counter({(f['fingerprint'],f['kind'],f['purpose']):f['statements_sent']for f in d['SQL_fingerprints']if f['role']=='foreground'and f['purpose']!='snapshot_export'})
            started={j['job_id']for j in jobs if j['phase']=='started'}
            assert set(d['batch_jobs'])==started and sum(d['batch_jobs'].values())==bg['batch_API']
            row=dict(variant=mode,repeat=repeat,HTTP_ms=p['HTTP_sum_ms'],HTTP_count=1,SQL_SENT=p['sql_statements_sent'],data=p['sql_data'],control=p['sql_control'],Ready=p['wait_cycles'],
                foreground=fg,background=bg,jobs=job_counts,native_business_counters=dict(native),actual_batches_per_job_counts=dict(Counter(d['batch_jobs'].values())),workflow_request=workflow[0],audit_derivative={k:r[k]for k in('path','sha256')},saved_metrics=d['metrics'])
            rows.append(row)
            if mode=='conservative'and repeat==0:
                first=next(j for j in jobs if j['phase']=='started');job_id=first['job_id'];selected=[j for j in jobs if j['job_id']==job_id]
                done=next(j for j in selected if j['phase']=='completed');region=first['native_event']['region']
                representative=dict(repeat=0,request=workflow[0]['request'],generation=workflow[0]['server_generation'],walker=workflow[0]['path'],job_id=job_id,
                    region=region,actual_audited_batches=d['batch_jobs'][job_id],worker_thread=first['observed_thread_id'],backend_PID=done['native_event']['backend_pid'],
                    worker_completed_paths=done['native_event']['paths'],worker_completed_payloads=done['native_event']['payloads'],kind=done['native_event']['kind'],
                    phases=[dict(phase=j['phase'],timestamp_ns=j['timestamp_ns'])for j in selected],
                    scope='Worker completed counts are NOT timely cache hits or proof of consumer service; no per-job purpose allocation inferred from aggregate SQL.',
                    aggregate_request_purposes=dict(foreground=fg['purpose'],background=bg['purpose']),audit_derivative=row['audit_derivative'],saved_metrics=d['metrics'])
                examples=[]
                for role,purpose in [('foreground','ordinary_path'),('foreground','payload'),('background_prefetch','ordinary_path'),('background_prefetch','payload')]:
                    selected_fps=[f for f in d['SQL_fingerprints']if f['role']==role and f['purpose']==purpose]
                    if selected_fps:examples.append(max(selected_fps,key=lambda f:f['statements_sent']))
                representative['SQL_fingerprint_examples']=examples
    unchanged=all(fingerprints[mode,r]==fingerprints['off',r]for mode in('conservative','four_removed')for r in range(5))
    assert unchanged
    variants={}
    for mode in MODES:
        rr=[r for r in rows if r['variant']==mode]
        variants[mode]=dict(n=5,HTTP_ms=cells[key][mode]['metrics']['HTTP_response_sum_ms'],vectors={
            'SQL_SENT':[r['SQL_SENT']for r in rr],'data':[r['data']for r in rr],'control':[r['control']for r in rr],'Ready':[r['Ready']for r in rr],
            'FG_path':[r['foreground']['purpose'].get('ordinary_path',0)for r in rr],'FG_payload':[r['foreground']['purpose'].get('payload',0)for r in rr],
            'FG_snapshot_export':[r['foreground']['purpose'].get('snapshot_export',0)for r in rr],
            'BG_SQL_SENT':[r['background']['SQL_SENT']for r in rr],'BG_Ready':[r['background']['Ready']for r in rr],
            'BG_path':[r['background']['purpose'].get('ordinary_path',0)for r in rr],'BG_payload':[r['background']['purpose'].get('payload',0)for r in rr],
            'jobs_started':[r['jobs'].get('started',0)for r in rr],'jobs_completed':[r['jobs'].get('completed',0)for r in rr],
            'jobs_finished':[r['jobs'].get('finished',0)for r in rr],'tree_proofs':[r['native_business_counters'].get('tree_proofs',0)for r in rr]})
    cons=[r for r in rows if r['variant']=='conservative'];base=[r for r in rows if r['variant']=='off']
    deltas=[]
    for b,c in zip(base,cons):
        sent=c['SQL_SENT']-b['SQL_SENT'];ready=c['Ready']-b['Ready'];assert sent==3+c['background']['SQL_SENT']and ready==3+c['background']['Ready']
        deltas.append(dict(repeat=b['repeat'],SQL_SENT_delta=sent,FG_snapshot_export_delta=3,BG_SQL_SENT=c['background']['SQL_SENT'],Ready_delta=ready,BG_Ready=c['background']['Ready']))
    result=dict(passed=True,kind='ONE bounded saved-derivative explanation; NOT a new experiment',case_key=key,
        selection=dict(criterion='Largest Conservative/Off median HTTP ratio among all22 complete valid-scale TPC-H queries',rank=1,candidates=22,ratio=ratio,percent_higher=(ratio-1)*100),
        accepted_export=ref(EXPORT),audit_index=ref(audit_path),publication_review=ref(REVIEW/'primary756-final-publication-review-v1.json'),variants=variants,rows=rows,
        evidence=dict(all_five_FG_path939_payload942=True,entire_FG_SQL_fingerprint_multiset_identical_after_excluding3snapshot_exports=unchanged,
            paired_repeat_extra_SQL_decomposition=deltas,
            interpretation='Additional background SQL and snapshot setup coexist with unchanged foreground SQL statement/fingerprint counts. This identifies extra observed work, not row-level duplication or a causal breakdown of elapsed milliseconds.'),
        representative=representative,
        limits=['n5 instrumented response wall, same PG-restarted/local-app-restarted regime; no CPU/network/server-time attribution.',
                'Job phase counts and native scoped counters filtered to the one business HTTP; 3 worker-native scopes may contribute to that HTTP.',
                'Publication/completed payload counts are not hits, unique nodes, timely service, or wasted-read proof.',
                'SQL text/fingerprints and parameter metadata retained; Bind values absent, so identical FG templates do not prove identical bound rows.',
                'Other four-statement variant shown as accepted context; asynchronous job counts differ and snapshot semantics are experimental.'],
        no_raw_reads=True,no_DB_or_runtime_jobs=True)
    p=output/'summary.json';p.write_text(json.dumps(result,indent=2)+'\n')
    with(output/'vectors.csv').open('w',newline='')as f:
        fields=['variant','repeat','HTTP_ms','HTTP_count','SQL_SENT','data','control','Ready','FG_path','FG_payload','FG_control','FG_SENT','FG_Ready','BG_path','BG_payload','BG_control','BG_SENT','BG_Ready','jobs_started','jobs_completed','jobs_finished']
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in rows:w.writerow({**{k:r[k]for k in fields if k in r},'FG_path':r['foreground']['purpose'].get('ordinary_path',0),'FG_payload':r['foreground']['purpose'].get('payload',0),'FG_control':r['foreground']['control'],'FG_SENT':r['foreground']['SQL_SENT'],'FG_Ready':r['foreground']['Ready'],'BG_path':r['background']['purpose'].get('ordinary_path',0),'BG_payload':r['background']['purpose'].get('payload',0),'BG_control':r['background']['control'],'BG_SENT':r['background']['SQL_SENT'],'BG_Ready':r['background']['Ready'],**{'jobs_'+k:r['jobs'].get(k,0)for k in('started','completed','finished')}})
    source=output/'source';source.mkdir();shutil.copyfile(Path(__file__),source/Path(__file__).name)
    manifest=dict(passed=True,source=ref(source/Path(__file__).name),summary=ref(p),CSV=ref(output/'vectors.csv'),inputs=dict(export=ref(EXPORT),audit_index=ref(audit_path)),only_one_case=True,all_cases_unchanged=True)
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(dict(passed=True,case=key,summary=ref(p),manifest=ref(output/'manifest.json'),explicit_quiet=True)),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();run(a.output)
