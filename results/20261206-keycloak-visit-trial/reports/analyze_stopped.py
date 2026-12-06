"""Deferred summary/catalog analysis for Keycloak AttributeRead vs visit port.

Run only after the explicit stopped index handoff. Follows exact index-bound
cell summaries and their canonical catalog refs; never reads raw SQL, event
ledgers, archives, or restore maps. Nested native scopes may be multiple per
request and are counted as observed, not normalized to one.
"""
import argparse, csv, hashlib, json
from pathlib import Path

OUT=Path(__file__).resolve().parent
MODES=('off','base','adaptive')
REPEATS=(0,1,2)
VARIANTS={
 'keycloak-attributes/original/moderate':'original',
 'keycloak-attributes/visit/moderate':'visit',
}
OP_COUNT=5
WORKFLOW_COUNT=6
EVALUATION_COUNT=3

def sha(data): return hashlib.sha256(data).hexdigest()
def load_bound(path, expected_sha=None):
    p=Path(path); b=p.read_bytes(); actual=sha(b)
    if expected_sha is not None: assert actual==expected_sha,(str(p),actual,expected_sha)
    return json.loads(b),actual

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--index',type=Path,required=True,help='Exact stopped trial18 index-final.json')
    args=ap.parse_args(); index_path=args.index.resolve()
    output_names=('summary.json','case-results.csv','operation-results.csv','rewrite-cost-off.csv','RESULTS-zh.md','manifest.json')
    assert not any((OUT/n).exists() for n in output_names)
    raw_index=index_path.read_bytes(); ix=json.loads(raw_index)
    assert ix.get('passed') is True and ix.get('source_after_passed') is True
    assert ix.get('tunnel_exit')==0 and ix.get('cleanup_errors')==[] and ix.get('guard_error') is None
    stopped=ix['stopped']['after']; assert stopped['pg_status']==3 and stopped['pidfile_exists'] is False
    owned=ix['owned_processes']; assert owned and all(p.get('exit_code') is not None for p in owned)
    rows=ix['rows']; assert len(rows)==18 and all(r.get('passed') is True for r in rows)

    cells={}; summaries=[]; catalog_by_variant={}; catalog_signatures={}; scope_cells=[]
    for indexed in rows:
        sref=indexed['summary']; sp=Path(sref['path']).resolve()
        assert sp.parents[1]==index_path.parent, 'Unexpected carried/external summary path'
        summary,summary_sha=load_bound(sp,sref['sha256']); cell=summary['cell']
        case=cell['case_id']; variant=VARIANTS[case]; mode=cell['mode']; repeat=cell['repeat']
        assert indexed['cell_id']==cell['cell_id'] and indexed['passed'] is True
        assert summary['passed'] is True and summary['native_and_physical_oracles_passed'] is True
        assert mode in MODES and repeat in REPEATS
        workflows=summary['workflows']; assert len(workflows)==WORKFLOW_COUNT
        assert sum(w['phase']=='cold' for w in workflows)==1
        assert sum(w['phase']=='warmup' for w in workflows)==2
        evals=[w for w in workflows if w['phase']=='evaluation']; assert len(evals)==EVALUATION_COUNT
        operation_ids=None; request_ids=[]
        op_times={}
        for workflow in workflows:
            requests=workflow['business_requests']; assert len(requests)==OP_COUNT
            ids=[r['operation_id'] for r in requests]
            if operation_ids is None: operation_ids=ids
            assert ids==operation_ids, 'Operation order changed across declared workflows'
            assert all(r['business_oracle_passed'] is True for r in requests)
            request_ids.extend(r['request_id'] for r in requests)
        assert len(request_ids)==WORKFLOW_COUNT*OP_COUNT and len(request_ids)==len(set(request_ids))
        for op_id in operation_ids:
            op_times[op_id]=[sum(float(r['http_ms']) for r in w['business_requests'] if r['operation_id']==op_id)/1
                             for w in evals]
            assert all(sum(r['operation_id']==op_id for r in w['business_requests'])==1 for w in evals)
        workflow_sums=[float(w['total_http_ms']) for w in evals]
        for w,total in zip(evals,workflow_sums):
            calculated=sum(float(r['http_ms']) for r in w['business_requests'])
            assert abs(calculated-total)<=1e-6*max(1.0,abs(total)), 'Workflow total differs from its five request durations'

        mechanism=summary['mechanism']; assert mechanism['passed'] is True
        scopes=mechanism.get('scopes',[])
        if mode=='off': assert scopes==[]
        # Preserve observed nested scope multiplicity. Validate request linkage,
        # but never assert one scope per request.
        request_set=set(request_ids); scope_by_request={}
        scope_counts={}; trace_rows=[]; scope_trace_counts={}
        for scope in scopes:
            rid=scope['request_id']; assert rid in request_set
            scope_by_request[rid]=scope_by_request.get(rid,0)+1
            for key,value in scope.get('counts',{}).items():
                if type(value) in (int,float): scope_counts[key]=scope_counts.get(key,0)+value
            traces=scope.get('region_traces',[]); assert isinstance(traces,list)
            scope_trace_counts[rid]=scope_trace_counts.get(rid,0)+len(traces)
            for trace in traces:
                assert isinstance(trace,dict)
                activations=int(trace.get('activations',0)); insertions=int(trace.get('insertions',0))
                trace_rows.append(dict(request_id=rid,activations=activations,insertions=insertions,
                    trained=int(trace.get('trained',0)),censored=bool(trace.get('censored',False)),
                    observed_insertions_per_activation=(insertions/activations if activations else None),
                    model_transition_samples=trace.get('transition_samples'),model_transition_mean=trace.get('transition_mean')))
        if mode!='off': assert set(scope_by_request)==set(request_ids)
        role_counts={}
        for item in summary.get('request_role_counts',[]):
            role=item['role']; row=role_counts.setdefault(role,dict(SENT=0,Ready=0))
            row['SENT']+=item['counts'].get('SENT',0); row['Ready']+=item['counts'].get('Ready',0)

        cref=summary['catalog']; catalog,cat_sha=load_bound(cref['path'],cref['sha256'])
        assert catalog.get('passed') is True
        walker_rows=[]
        for walker in catalog['walkers']:
            regions=walker.get('regions',{}); blocks=walker.get('blocks',[])
            walker_rows.append(dict(walker=walker['walker'],sqlblock_count=len(blocks),sqlregion_count=len(regions)))
        signature=json.dumps(walker_rows,sort_keys=True)
        catalog_by_variant.setdefault(variant,set()).add(cat_sha)
        catalog_signatures.setdefault(variant,set()).add(signature)
        catalog_ref=dict(path=cref['path'],sha256=cat_sha,walkers=walker_rows)

        eval_mean=sum(workflow_sums)/EVALUATION_COUNT
        per_op={op:sum(vals)/EVALUATION_COUNT for op,vals in op_times.items()}
        key=(variant,mode,repeat); assert key not in cells
        cells[key]=dict(case_id=case,process_workflow_mean_ms=eval_mean,
            process_evaluation_workflow_sums_ms=workflow_sums,process_operation_means_ms=per_op,
            operation_evaluation_vectors_ms=op_times,operation_ids=operation_ids,summary_sha256=summary_sha,
            catalog=catalog_ref,scope_count=len(scopes),scopes_per_request=scope_by_request,
            region_traces_per_request=scope_trace_counts,region_trace_count=len(trace_rows),region_traces=trace_rows,
            actual_native_scope_counters=scope_counts,request_role_SQL_SENT_Ready=role_counts)
        summaries.append(dict(cell_id=cell['cell_id'],case_id=case,variant=variant,mode=mode,repeat=repeat,
            path=str(sp),sha256=summary_sha,catalog=catalog_ref))
        scope_cells.append(dict(variant=variant,mode=mode,repeat=repeat,case_id=case,
            native_scope_count=len(scopes),scopes_per_request=scope_by_request,region_trace_count=len(trace_rows),
            actual_native_scope_counters=scope_counts,region_traces=trace_rows,SQL_SENT_Ready=role_counts))

    variants=('original','visit')
    assert set(catalog_by_variant)==set(variants)
    assert all(len(catalog_by_variant[v])==1 and len(catalog_signatures[v])==1 for v in variants)
    assert len(cells)==18
    operation_ids=None
    result_by_variant={}
    for variant in variants:
        process={m:[cells[(variant,m,r)]['process_workflow_mean_ms'] for r in REPEATS] for m in MODES}
        workflow_modes={m:sum(process[m])/3 for m in MODES}
        opids=cells[(variant,'off',0)]['operation_ids']
        if operation_ids is None: operation_ids=opids
        assert opids==operation_ids, 'Original and visit operation order differs'
        op_result={}
        for op in opids:
            op_proc={m:[cells[(variant,m,r)]['process_operation_means_ms'][op] for r in REPEATS] for m in MODES}
            op_means={m:sum(op_proc[m])/3 for m in MODES}
            op_result[op]=dict(process_means_ms=op_proc,mode_mean_ms=op_means,
              base_over_off=op_means['base']/op_means['off'],adaptive_over_off=op_means['adaptive']/op_means['off'])
        result_by_variant[variant]=dict(process_workflow_means_ms=process,mode_workflow_mean_ms=workflow_modes,
          base_over_off=workflow_modes['base']/workflow_modes['off'],adaptive_over_off=workflow_modes['adaptive']/workflow_modes['off'],
          operation_results=op_result)
    rewrite={}
    for metric in ('workflow','operation'):
        names=['workflow'] if metric=='workflow' else operation_ids
        for name in names:
            off_orig=[cells[('original','off',r)]['process_workflow_mean_ms'] if metric=='workflow'
                      else cells[('original','off',r)]['process_operation_means_ms'][name] for r in REPEATS]
            off_visit=[cells[('visit','off',r)]['process_workflow_mean_ms'] if metric=='workflow'
                       else cells[('visit','off',r)]['process_operation_means_ms'][name] for r in REPEATS]
            rewrite[name]=dict(original_off_process_ms=off_orig,visit_off_process_ms=off_visit,
                paired_visit_over_original=[b/a for a,b in zip(off_orig,off_visit)],
                paired_delta_visit_minus_original_ms=[b-a for a,b in zip(off_orig,off_visit)],
                mean_original_off_ms=sum(off_orig)/3,mean_visit_off_ms=sum(off_visit)/3,
                visit_over_original=(sum(off_visit)/3)/(sum(off_orig)/3),
                mean_delta_ms=sum(off_visit)/3-sum(off_orig)/3)
    # Collapse observed counters by variant/mode; scope counts are independent
    # and can exceed request counts for nested visits.
    mode_counters={v:{m:{} for m in MODES} for v in variants}
    trace_summary={v:{m:dict(scope_count=0,request_count=0,requests_with_multiple_scopes=0,
        trace_count=0,activations=0,insertions=0,trained=0,censored_traces=0,
        observed_insertions_per_activation=None,model_transition_samples_present=0,model_transition_mean_present=0) for m in MODES} for v in variants}
    sql_roles={v:{m:{} for m in MODES} for v in variants}
    for (variant,mode,repeat),cell in cells.items():
        for k,val in cell['actual_native_scope_counters'].items():
            mode_counters[variant][mode][k]=mode_counters[variant][mode].get(k,0)+val
        tr=trace_summary[variant][mode]
        tr['scope_count']+=cell['scope_count']; tr['request_count']+=len(cell['scopes_per_request'])
        tr['requests_with_multiple_scopes']+=sum(n>1 for n in cell['scopes_per_request'].values())
        tr['trace_count']+=cell['region_trace_count']
        tr['activations']+=sum(x['activations'] for x in cell['region_traces'])
        tr['insertions']+=sum(x['insertions'] for x in cell['region_traces'])
        tr['trained']+=sum(x['trained'] for x in cell['region_traces'])
        tr['censored_traces']+=sum(x['censored'] for x in cell['region_traces'])
        tr['model_transition_samples_present']+=sum(x['model_transition_samples'] is not None for x in cell['region_traces'])
        tr['model_transition_mean_present']+=sum(x['model_transition_mean'] is not None for x in cell['region_traces'])
        for role,counts in cell['request_role_SQL_SENT_Ready'].items():
            dst=sql_roles[variant][mode].setdefault(role,dict(SENT=0,Ready=0))
            dst['SENT']+=counts['SENT']; dst['Ready']+=counts['Ready']
    for v in variants:
        for m in MODES:
            tr=trace_summary[v][m]
            tr['observed_insertions_per_activation']=tr['insertions']/tr['activations'] if tr['activations'] else None
    # Two case-level rows, each mode vector kept as JSON in one CSV cell.
    case_header=['variant','Off process means ms [r0,r1,r2]','Base process means ms [r0,r1,r2]',
        'Adaptive process means ms [r0,r1,r2]','Off mean ms','Base mean ms','Adaptive mean ms','Base/Off','Adaptive/Off']
    with (OUT/'case-results.csv').open('x',newline='') as f:
        w=csv.writer(f); w.writerow(case_header)
        for v in variants:
            r=result_by_variant[v]; means=r['mode_workflow_mean_ms']
            row=[v]+[json.dumps(r['process_workflow_means_ms'][m]) for m in MODES]+[means[m] for m in MODES]+[r['base_over_off'],r['adaptive_over_off']]
            assert len(row)==len(case_header); w.writerow(row)
    op_header=['variant','operation_id','Off process means ms [r0,r1,r2]','Base process means ms [r0,r1,r2]',
        'Adaptive process means ms [r0,r1,r2]','Off mean ms','Base mean ms','Adaptive mean ms','Base/Off','Adaptive/Off']
    with (OUT/'operation-results.csv').open('x',newline='') as f:
        w=csv.writer(f); w.writerow(op_header)
        for v in variants:
            for op in operation_ids:
                r=result_by_variant[v]['operation_results'][op]; means=r['mode_mean_ms']
                row=[v,op]+[json.dumps(r['process_means_ms'][m]) for m in MODES]+[means[m] for m in MODES]+[r['base_over_off'],r['adaptive_over_off']]
                assert len(row)==len(op_header); w.writerow(row)
    with (OUT/'rewrite-cost-off.csv').open('x',newline='') as f:
        h=['measure','original Off process vector ms [r0,r1,r2]','visit Off process vector ms [r0,r1,r2]',
           'paired visit/original ratios','paired delta visit-original ms','mean original ms','mean visit ms','visit/original mean ratio','mean delta ms']
        w=csv.writer(f); w.writerow(h)
        for name,r in rewrite.items():
            row=[name,json.dumps(r['original_off_process_ms']),json.dumps(r['visit_off_process_ms']),
                 json.dumps(r['paired_visit_over_original']),json.dumps(r['paired_delta_visit_minus_original_ms']),
                 r['mean_original_off_ms'],r['mean_visit_off_ms'],r['visit_over_original'],r['mean_delta_ms']]
            assert len(row)==len(h); w.writerow(row)
    summary=dict(schema='keycloak-attribute-visit-trial18-summary-v1',index=dict(path=str(index_path),sha256=sha(raw_index)),
      status=dict(passed=True,source_after_passed=True,PG_status=3,no_pid=True,all_owned_processes_exited=True,tunnel_exit=0,
        cleanup_errors=[],guard_error=None,cells=18,summary_hashes_verified=18,variants=list(variants),modes=list(MODES),repeats=3),
      estimand='Per variant/mode, first average three evaluation workflow HTTP sums within each fresh process, then mean the three process points. Each process has six workflows with five operations each. Per-operation means are likewise averaged within process before the three-process mean. No request pooling.',
      workflow_results=result_by_variant,rewrite_cost_visit_off_vs_original_off=rewrite,
      catalogs_by_variant={v:dict(sha256=next(iter(catalog_by_variant[v])),walkers=cells[(v,'off',0)]['catalog']['walkers']) for v in variants},
      actual_native_scope_counters_by_variant_mode=mode_counters,
      actual_scope_and_region_trace_summary_by_variant_mode=trace_summary,
      actual_scope_details_by_cell=scope_cells,
      request_role_SQL_SENT_Ready_by_variant_mode=sql_roles,
      exact_index_bound_summary_and_catalog_refs=summaries,
      semantic_acceptance=dict(full_report_and_physical_state_all_cells=True,
         all_five_operations_each_workflow_oracle_passed=True,
         fixed_fixture_original_oracle_includes_diagnostic_trace=True),
      limits=['Nested scope count is observed and may be greater than one per request; no one-scope/request assumption.',
        'Static SQLBlock/SQLRegion catalog counts are separate from runtime scopes/traces/jobs/publications and SQL SENT/Ready.',
        'Region trace activations/insertions and their observed insertion-per-activation ratio are actual diagnostics, not the model predicted transition mean.',
        'No model-accuracy or causal-effect claim; three repeats use fixed fixtures and are descriptive.'])
    (OUT/'summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
    md=['# Keycloak AttributeRead / visit trial：停止后摘要分析','',
      '按显式停止index的18个summary和其canonical catalog引用分析；2个variant × 3个mode × 3个独立进程重复。每进程6个workflow、每workflow5个operation；主指标先在进程内对3个evaluation workflow求均值，再对3个进程求均值。每个operation也先在进程内对3个evaluation出现值求均值。', '',
      '## 结果', '']
    for v in variants:
        r=result_by_variant[v]; m=r['mode_workflow_mean_ms']
        md.append(f"- {v} workflow mean：Off/Base/Adaptive {m['off']:.3f}/{m['base']:.3f}/{m['adaptive']:.3f} ms；Base/Off {r['base_over_off']:.4f}，Adaptive/Off {r['adaptive_over_off']:.4f}。")
    md += ['', 'Off下visit/original是代码改写成本比较；各operation和配对重复保留在rewrite-cost-off.csv。适用语义只限固定fixture；original oracle逐字段核对report和诊断trace，state acceptance按cell保存。', '',
      '## 目录与实际运行计数','']
    for v in variants:
        md.append(f"- {v} catalog："+'；'.join(f"{w['walker']} SQLBlock={w['sqlblock_count']} / SQLRegion={w['sqlregion_count']}" for w in cells[(v,'off',0)]['catalog']['walkers']))
        for m in MODES:
            q=trace_summary[v][m]
            md.append(f"  - {m}: scopes={q['scope_count']}，region traces={q['trace_count']}，activations={q['activations']}，insertions={q['insertions']}，trained={q['trained']}，censored={q['censored_traces']}，observed insertions/activation={q['observed_insertions_per_activation']}。")
    md += ['', 'scope数按实际scope记录统计，嵌套walker可使每请求多个scope。job/completion/publication原始计数与region trace、静态catalog、SQL SENT/Ready分开保存在summary.json。无region执行不推断语义无效或模型不准确；无准确率与因果效应结论。']
    (OUT/'RESULTS-zh.md').write_text('\n'.join(md)+'\n')
    source_ready_path=OUT/'source-ready-v1.json'; source_ready=json.loads(source_ready_path.read_text())
    outputs=['analyze_stopped.py','case-results.csv','operation-results.csv','rewrite-cost-off.csv','summary.json','RESULTS-zh.md']
    manifest=dict(source_only=False,analysis_executed=True,cells_verified=18,
       source_ready_receipt=dict(path=str(source_ready_path),sha256=sha(source_ready_path.read_bytes()),data=source_ready),
       outputs=[dict(path=n,bytes=(OUT/n).stat().st_size,sha256=sha((OUT/n).read_bytes())) for n in outputs],
       total_bytes=sum((OUT/n).stat().st_size for n in outputs),index_path=str(index_path),
       raw_sql_read=False,event_ledger_read=False,archive_or_restore_read=False)
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
    assert sum(p.stat().st_size for p in OUT.iterdir() if p.is_file())<=2*1024*1024
    print(json.dumps(dict(source_only=False,analysis_executed=True,cells_verified=18,
      variants=list(variants),workflow_files_written=True,operation_rows=2*OP_COUNT,
      nested_scope_counts_reported=True,output_bytes=manifest['total_bytes']),ensure_ascii=False))
if __name__=='__main__': main()
