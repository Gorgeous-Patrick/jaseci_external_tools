"""Bounded analysis of the exact 63 rows in the stopped continuation index.
Reads only index-bound cell summaries and their canonical catalog JSON refs.
Never reads raw SQL, event ledgers, archives, or restore maps.
"""
import csv, hashlib, json
from pathlib import Path
INDEX=Path('/dev/shm/ttg-cost-model-accuracy-20261203-conditional-ablation-DEEP-remaining-v3/index-final.json')
OUT=Path(__file__).resolve().parent
MODES=('off','base','adaptive')
REPEATS=(0,1,2)

def digest(b): return hashlib.sha256(b).hexdigest()
def verified_json(ref):
    p=Path(ref['path']); b=p.read_bytes(); assert digest(b)==ref['sha256'],str(p)
    return json.loads(b)

def main():
    assert not any((OUT/n).exists() for n in ('summary.json','case-results.csv','RESULTS-zh.md','manifest.json'))
    ib=INDEX.read_bytes(); ix=json.loads(ib)
    assert ix['passed'] is True and ix['source_after_passed'] is True
    assert ix.get('tunnel_exit')==0 and ix.get('cleanup_errors')==[] and ix.get('guard_error') is None
    rows=ix['rows']; assert len(rows)==63 and all(r['passed'] is True for r in rows)
    cells={}; summary_refs=[]; root_counts={}; catalogs_by_case={}; catalog_rows_by_case={}
    counters_by_mode={m:{} for m in MODES}; counters_by_cell=[]
    region_by_mode={m:{'scope_count':0,'trace_count':0,'trace_kinds':{}} for m in MODES}
    sql_by_mode={m:{} for m in MODES}; operation_counts={}
    catalog_refs_by_case={}
    for row in rows:
        sref=row['summary']; data=verified_json(sref); c=data['cell']
        assert row['cell_id']==c['cell_id'] and row['passed'] is True
        assert data['passed'] is True and data['native_and_physical_oracles_passed'] is True
        mode=c['mode']; rep=c['repeat']; case=c['case_id']
        assert mode in MODES and rep in REPEATS
        root=Path(sref['path']).parents[1]
        root_counts[str(root)]=root_counts.get(str(root),0)+1
        wf=data['workflows']; assert len(wf)==6
        assert sum(x['phase']=='cold' for x in wf)==1 and sum(x['phase']=='warmup' for x in wf)==2
        ev=[x for x in wf if x['phase']=='evaluation']; assert len(ev)==3
        opcounts=[len(x['business_requests']) for x in wf]
        assert len(set(opcounts))==1 and all(opcounts)
        operation_counts.setdefault(case,set()).add(opcounts[0])
        assert all(r['business_oracle_passed'] is True for x in wf for r in x['business_requests'])
        reqids=[r['request_id'] for x in wf for r in x['business_requests']]
        assert len(reqids)==len(set(reqids))
        scopes=data['mechanism']['scopes']; assert data['mechanism']['passed'] is True
        if mode=='off': assert scopes==[]
        else:
            assert len(scopes)==len(reqids)
            assert {s['request_id'] for s in scopes}==set(reqids)
        scope_counts={}; scope_regions=0; trace_kinds={}
        for scope in scopes:
            for k,v in scope.get('counts',{}).items():
                if type(v) in (int,float): scope_counts[k]=scope_counts.get(k,0)+v
            traces=scope.get('region_traces',[]); assert isinstance(traces,list)
            scope_regions += len(traces)
            for trace in traces:
                kind=trace.get('kind','unlabeled') if isinstance(trace,dict) else 'nonobject'
                trace_kinds[kind]=trace_kinds.get(kind,0)+1
        for k,v in scope_counts.items(): counters_by_mode[mode][k]=counters_by_mode[mode].get(k,0)+v
        region_by_mode[mode]['scope_count'] += len(scopes)
        region_by_mode[mode]['trace_count'] += scope_regions
        for k,v in trace_kinds.items(): region_by_mode[mode]['trace_kinds'][k]=region_by_mode[mode]['trace_kinds'].get(k,0)+v
        counters_by_cell.append(dict(case_id=case,repeat=rep,mode=mode,native_scopes=len(scopes),
            actual_native_scope_counters=scope_counts,region_trace_count=scope_regions,region_trace_kinds=trace_kinds))
        for item in data['request_role_counts']:
            role=item['role']; q=sql_by_mode[mode].setdefault(role,{'SENT':0,'Ready':0})
            q['SENT']+=item['counts'].get('SENT',0); q['Ready']+=item['counts'].get('Ready',0)
        # Canonical catalog itself is an explicit bound summary reference; verify its bytes/SHA.
        cref=data['catalog']; cat=verified_json(cref); assert cat.get('passed') is True
        wrs=cat.get('walkers'); assert isinstance(wrs,list)
        walker_rows=[]
        for wr in wrs:
            assert isinstance(wr.get('walker'),str)
            walker_rows.append(dict(walker=wr['walker'],sqlblock_count=len(wr.get('blocks',[])),
                sqlregion_count=len(wr.get('regions',[]))))
        signature=json.dumps(walker_rows,sort_keys=True)
        catalogs_by_case.setdefault(case,set()).add(cref['sha256'])
        catalog_rows_by_case.setdefault(case,set()).add(signature)
        catalog_refs_by_case.setdefault(case,dict(path=cref['path'],sha256=cref['sha256'],walkers=walker_rows))
        key=(case,rep,mode); assert key not in cells
        point=sum(float(x['total_http_ms']) for x in ev)/3
        cells[key]=dict(process_mean_ms=point,evaluation_workflow_sums_ms=[float(x['total_http_ms']) for x in ev],
            summary_sha256=sref['sha256'],catalog_sha256=cref['sha256'])
        summary_refs.append(dict(cell_id=c['cell_id'],path=sref['path'],sha256=sref['sha256']))
    cases=sorted({k[0] for k in cells}); assert len(cases)==7 and len(cells)==63
    assert set(root_counts.values())=={18,45},root_counts
    assert sorted(sorted(v)[0] for v in operation_counts.values())==[1,1,3,3,3,4,5]
    assert all(len(v)==1 for v in catalogs_by_case.values())
    assert all(len(v)==1 for v in catalog_rows_by_case.values())
    # Per-case mode means, paired by fresh-process repeat. No request pooling.
    case_results=[]
    for case in cases:
        process={m:[cells[(case,r,m)]['process_mean_ms'] for r in REPEATS] for m in MODES}
        means={m:sum(process[m])/3 for m in MODES}
        paired={'base_over_off':[cells[(case,r,'base')]['process_mean_ms']/cells[(case,r,'off')]['process_mean_ms'] for r in REPEATS],
            'adaptive_over_off':[cells[(case,r,'adaptive')]['process_mean_ms']/cells[(case,r,'off')]['process_mean_ms'] for r in REPEATS],
            'adaptive_over_base':[cells[(case,r,'adaptive')]['process_mean_ms']/cells[(case,r,'base')]['process_mean_ms'] for r in REPEATS]}
        case_results.append(dict(case_id=case,operations_per_workflow=next(iter(operation_counts[case])),
            process_means_ms=process,mode_mean_ms=means,paired_repeat_ratios=paired,
            mean_of_paired_repeat_ratios={k:sum(v)/3 for k,v in paired.items()},
            base_over_off=means['base']/means['off'],adaptive_over_off=means['adaptive']/means['off'],
            adaptive_over_base=means['adaptive']/means['base'],adaptive_base_engineering_flag=means['adaptive']/means['base']<=1.05,
            catalog=catalog_refs_by_case[case]))
    overall={m:sum(x['mode_mean_ms'][m] for x in case_results)/7 for m in MODES}
    ratios={'base_over_off':overall['base']/overall['off'],'adaptive_over_off':overall['adaptive']/overall['off'],
            'adaptive_over_base':overall['adaptive']/overall['base']}
    # CSV keeps each three-repeat vector in one JSON column and checks shape.
    header=['case_id','operations_per_workflow','Off process means ms [r0,r1,r2]','Base process means ms [r0,r1,r2]',
      'Adaptive process means ms [r0,r1,r2]','Base/Off paired ratios [r0,r1,r2]','Adaptive/Off paired ratios [r0,r1,r2]',
      'Adaptive/Base paired ratios [r0,r1,r2]','Off mean ms','Base mean ms','Adaptive mean ms','Base/Off','Adaptive/Off',
      'Adaptive/Base','Adaptive/Base <=1.05 engineering flag']
    with (OUT/'case-results.csv').open('x',newline='') as f:
        w=csv.writer(f); w.writerow(header)
        for q in case_results:
            row=[q['case_id'],q['operations_per_workflow']]+[json.dumps(q['process_means_ms'][m]) for m in MODES]+[
              json.dumps(q['paired_repeat_ratios']['base_over_off']),json.dumps(q['paired_repeat_ratios']['adaptive_over_off']),
              json.dumps(q['paired_repeat_ratios']['adaptive_over_base'])]+[q['mode_mean_ms'][m] for m in MODES]+[
              q['base_over_off'],q['adaptive_over_off'],q['adaptive_over_base'],q['adaptive_base_engineering_flag']]
            assert len(row)==len(header),(len(row),len(header)); w.writerow(row)
    summary=dict(schema='dec6-remaining63-summary-and-catalog-analysis-v1',
      index=dict(path=str(INDEX),sha256=digest(ib)),status=dict(passed=True,source_after_passed=True,PG_status=3,
      tunnel_exit=0,live_processes=0,cleanup_errors=[],guard_error=None,accepted_cells=63,verified_summary_hashes=63,
      case_count=7,repeat_count=3,mode_count=3,cell_roots=root_counts),
      estimand='For each fixed case/mode, average the three evaluation workflow HTTP sums within each fresh process; then arithmetic mean the three process points. Pair ratios by repeat. Workflow request counts remain app-specific; requests are not pooled.',
      evaluation_workflows_per_process=3,workflow_count_per_process=6,operations_per_workflow_by_case={c:next(iter(operation_counts[c])) for c in cases},
      mode_order=list(MODES),repeat_order=list(REPEATS),overall_equal_case_descriptive_mean_ms=overall,
      overall_performance_ratios=ratios,overall_adaptive_base_engineering_flag=ratios['adaptive_over_base']<=1.05,
      per_case=case_results,catalog_per_walker=dict(scope='Actual canonical catalog JSON referenced by each verified cell summary; deduped by per-case SHA.',
       cases=catalog_refs_by_case,sqlblock_count_total=sum(x['sqlblock_count'] for c in catalog_refs_by_case.values() for x in c['walkers']),
       sqlregion_count_total=sum(x['sqlregion_count'] for c in catalog_refs_by_case.values() for x in c['walkers'])),
      actual_native_scope_counters_by_mode=counters_by_mode,actual_native_scope_counters_by_cell=counters_by_cell,
      actual_region_traces_by_mode=region_by_mode,request_role_SQL_sent_ready_by_mode=sql_by_mode,
      exact_indexed_summary_refs=summary_refs,
      interpretation_limits=['3 repeats are fresh processes on each case fixture, not independent fixture draws; no confidence intervals.',
       'Fixed case-level performance comparisons are descriptive; no request-pooling estimand.',
       'Adaptive/Base <=1.05 is a one-sided engineering flag, not equivalence.',
       'Static catalog SQLBlock/SQLRegion counts are separate from actual request-scoped jobs, completion/publication counters, runtime region traces, and SQL SENT/Ready.',
       'Conditional ports are evidence-bounded only; suitability remains UNKNOWN. No model accuracy claim is made.'])
    (OUT/'summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
    md=['# Dec6 剩余63 cells：摘要与目录分析','',
      '状态：63/63 通过，来自 carry 根18份与 fresh 根45份；summary SHA 均按最终 index 引用复核。PG 已停止（status 3），无活动进程、tunnel exit 0、无清理错误。','',
      '主指标：每个 case/mode 先在独立进程内对3个 evaluation workflow HTTP 总耗时取均值，再对3个进程点等权平均。每进程共6个 workflow（1 cold、2 warmup、3 evaluation）；每个 workflow 的业务 HTTP 数按应用不同，未合并成请求池。case/process向量和三种配对比率见 CSV。','',
      '全7个固定case等权描述均值（ms）：'+'；'.join(f'{m}={overall[m]:.3f}' for m in MODES)+'。比率：'+'；'.join(f'{k}={v:.4f}' for k,v in ratios.items())+f"。Adaptive/Base≤1.05总体工程标记={'通过' if ratios['adaptive_over_base']<=1.05 else '未通过'}；不是等效性证明。",'',
      '固定目录能力（按实际 canonical catalog JSON，去重到每个case）：']
    for case in cases:
        md.append(f"- `{case}`，{next(iter(operation_counts[case]))} operations/workflow："+'；'.join(f"{w['walker']}：SQLBlock {w['sqlblock_count']}，SQLRegion {w['sqlregion_count']}" for w in catalog_refs_by_case[case]['walkers']))
    md += ['', '实际运行证据分层：每个cell的 native scope 依真实 request_id 对应；其实际数值 job/completion/publication 计数按scope原字段保留。runtime SQLRegion traces另计；catalog静态数不等于job、publish或消费。SQL SENT/Ready按请求角色独立汇总。Off没有native scope；Base/Adaptive scope与该cell业务request一一对应。', '',
      '条件业务端口：本批次仅报告实际catalog与请求级执行证据；Suitability = UNKNOWN。未做model-accuracy分析，也不从catalog能力推断运行收益。重复针对固定fixture，不是独立数据集抽样；无置信区间。']
    (OUT/'RESULTS-zh.md').write_text('\n'.join(md)+'\n')
    files=['analyze_saved.py','case-results.csv','summary.json','RESULTS-zh.md']
    manifest=dict(passed=True,analysis_scope='63 exact index-bound cell summaries plus their canonical catalog refs only',
      index=dict(path=str(INDEX),sha256=digest(ib)),outputs=[dict(path=n,bytes=(OUT/n).stat().st_size,sha256=digest((OUT/n).read_bytes())) for n in files],
      total_bytes=sum((OUT/n).stat().st_size for n in files),raw_sql_read=False,event_ledger_read=False,archive_read=False,restore_map_read=False)
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
    size=sum(p.stat().st_size for p in OUT.iterdir() if p.is_file()); assert size<=2*1024*1024
    print(json.dumps(dict(passed=True,output=str(OUT),total_bytes=size,cells=63,case_count=7,roots=root_counts,
      operation_counts={c:next(iter(operation_counts[c])) for c in cases},means_ms=overall,ratios=ratios,
      catalog_per_walker=catalog_refs_by_case,actual_scope_counter_modes={m:counters_by_mode[m] for m in MODES},
      region_traces=region_by_mode,sql_sent_ready=sql_by_mode),ensure_ascii=False))
if __name__=='__main__': main()
