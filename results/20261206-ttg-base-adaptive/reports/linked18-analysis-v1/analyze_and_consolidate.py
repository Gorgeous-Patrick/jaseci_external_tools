"""Deferred linked18 summary/catalog analysis plus separate core17 table.

Run only after explicit stopped-index handoff. Reads the supplied index, its
exact summary refs, and each summary's exact canonical catalog ref. Also reads
the two existing compact summaries/manifests. Never reads raw SQL, event
ledgers, archives, or restore maps. No model-accuracy analysis is performed.
"""
import argparse, csv, hashlib, json
from pathlib import Path

OUT=Path(__file__).resolve().parent
MODES=('off','base','adaptive')
REPEATS=(0,1,2)
DEEP_DIR=Path(__file__).resolve().parents[2]/'ttg-conditional-ablation-20261206/deep-summary-analysis-v1'
REMAINING_DIR=Path(__file__).resolve().parents[2]/'ttg-conditional-ablation-20261206/remaining-summary-analysis-v1'

def sha(data): return hashlib.sha256(data).hexdigest()
def load_bound(path, expected_sha=None):
    p=Path(path); b=p.read_bytes(); actual=sha(b)
    if expected_sha is not None: assert actual==expected_sha,(str(p),actual,expected_sha)
    return json.loads(b),actual

def output_hash(path): return sha(Path(path).read_bytes())
def previous_summary(directory):
    manifest,_=load_bound(directory/'manifest.json')
    entry=next(x for x in manifest['outputs'] if x['path']=='summary.json')
    summary,actual=load_bound(directory/'summary.json',entry['sha256'])
    return summary,dict(path=str(directory/'summary.json'),sha256=actual,manifest_sha256=output_hash(directory/'manifest.json'))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--index',type=Path,required=True,help='Exact linked18 index-final.json from the explicit stopped handoff')
    args=ap.parse_args(); index_path=args.index.resolve()
    assert not any((OUT/n).exists() for n in ('summary.json','linked18-case-results.csv','core17-plus-linked2.csv','RESULTS-zh.md','manifest.json'))
    raw_index=index_path.read_bytes(); ix=json.loads(raw_index)
    assert ix.get('passed') is True and ix.get('source_after_passed') is True
    assert ix.get('tunnel_exit')==0 and ix.get('cleanup_errors')==[] and ix.get('guard_error') is None
    stopped=ix['stopped']['after']; assert stopped['pg_status']==3 and stopped['pidfile_exists'] is False
    owned=ix['owned_processes']; assert owned and all(p.get('exit_code') is not None for p in owned)
    rows=ix['rows']; assert len(rows)==18 and all(r.get('passed') is True for r in rows)
    cell_root=index_path.parent
    cells={}; catalogs={}; summary_refs=[]; summary_roots=set(); catalog_refs={}
    counters={m:{} for m in MODES}; region_modes={m:dict(scope_count=0,trace_count=0,activations=0,insertions=0,trained=0,censored=0,observed_insertions_per_activation=None,scopes_with_transition_sample_mean=0) for m in MODES}
    per_cell=[]; sql_roles={m:{} for m in MODES}; case_op_counts={}
    for indexed in rows:
        sr=indexed['summary']; sp=Path(sr['path']).resolve(); assert sp.parents[1]==cell_root, 'Carry/external summary outside the fresh linked18 root'
        summary,summary_sha=load_bound(sp,sr['sha256']); c=summary['cell']; case=c['case_id']; mode=c['mode']; rep=c['repeat']
        assert indexed['cell_id']==c['cell_id'] and indexed['passed'] is True
        assert summary['passed'] is True and summary['native_and_physical_oracles_passed'] is True
        assert mode in MODES and rep in REPEATS
        wf=summary['workflows']; assert len(wf)==6
        assert sum(w['phase']=='cold' for w in wf)==1 and sum(w['phase']=='warmup' for w in wf)==2
        ev=[w for w in wf if w['phase']=='evaluation']; assert len(ev)==3
        ops=[len(w['business_requests']) for w in wf]
        assert ops==[4]*6, 'Linked18 frozen request shape is four operations in every workflow'
        case_op_counts.setdefault(case,set()).add(4)
        request_ids=[r['request_id'] for w in wf for r in w['business_requests']]
        assert len(request_ids)==24 and len(set(request_ids))==24
        assert all(r['business_oracle_passed'] is True for w in wf for r in w['business_requests'])
        scopes=summary['mechanism']['scopes']; assert summary['mechanism']['passed'] is True
        if mode=='off': assert scopes==[]
        else: assert len(scopes)==len(request_ids) and {s['request_id'] for s in scopes}==set(request_ids)
        cell_counts={}; trace_rows=[]; activations=insertions=trained=censored=traces_count=0; trace_with_estimate=0
        for scope in scopes:
            for k,v in scope.get('counts',{}).items():
                if type(v) in (int,float): cell_counts[k]=cell_counts.get(k,0)+v
            traces=scope.get('region_traces',[]); assert isinstance(traces,list); traces_count+=len(traces)
            for trace in traces:
                assert isinstance(trace,dict)
                a=int(trace.get('activations',0)); ins=int(trace.get('insertions',0)); tr=int(trace.get('trained',0)); cen=int(bool(trace.get('censored',False)))
                activations+=a; insertions+=ins; trained+=tr; censored+=cen
                observed_mean=(ins/a) if a else None
                if 'transition_samples' in trace or 'transition_mean' in trace: trace_with_estimate+=1
                trace_rows.append(dict(request_id=scope['request_id'],activations=a,insertions=ins,trained=tr,censored=bool(trace.get('censored',False)),
                    observed_insertions_per_activation=observed_mean,
                    model_transition_samples=trace.get('transition_samples'),model_transition_mean=trace.get('transition_mean')))
        if mode=='base': assert traces_count==0, 'Base mode must have zero SQLRegion traces'
        for k,v in cell_counts.items(): counters[mode][k]=counters[mode].get(k,0)+v
        rm=region_modes[mode]; rm['scope_count']+=len(scopes); rm['trace_count']+=traces_count
        rm['activations']+=activations; rm['insertions']+=insertions; rm['trained']+=trained; rm['censored']+=censored; rm['scopes_with_transition_sample_mean']+=trace_with_estimate
        for item in summary.get('request_role_counts',[]):
            role=item['role']; totals=sql_roles[mode].setdefault(role,{'SENT':0,'Ready':0})
            totals['SENT']+=item['counts'].get('SENT',0); totals['Ready']+=item['counts'].get('Ready',0)
        cref=summary['catalog']; cat,cat_sha=load_bound(cref['path'],cref['sha256']); assert cat.get('passed') is True
        walker_rows=[]
        for wr in cat['walkers']:
            regions=wr.get('regions',{}); blocks=wr.get('blocks',[])
            walker_rows.append(dict(walker=wr['walker'],sqlblock_count=len(blocks),sqlregion_count=len(regions)))
        signature=json.dumps(walker_rows,sort_keys=True)
        catalogs.setdefault(case,set()).add(cat_sha); catalogs.setdefault(case+'#walker_counts',set()).add(signature)
        catalog_refs.setdefault(case,dict(path=cref['path'],sha256=cat_sha,walkers=walker_rows))
        key=(case,rep,mode); assert key not in cells
        cells[key]=dict(process_mean_ms=sum(float(w['total_http_ms']) for w in ev)/3,
            evaluation_workflow_sums_ms=[float(w['total_http_ms']) for w in ev],summary_sha256=summary_sha,catalog_sha256=cat_sha)
        summary_refs.append(dict(cell_id=c['cell_id'],path=str(sp),sha256=summary_sha))
        per_cell.append(dict(case_id=case,repeat=rep,mode=mode,native_scope_count=len(scopes),actual_native_counters=cell_counts,
            region_trace_count=traces_count,region_activations=activations,region_insertions=insertions,region_trained=trained,
            region_censored_traces=censored,region_observed_insertions_per_activation=(insertions/activations if activations else None),
            traces=trace_rows))
    cases=sorted({x[0] for x in cells}); assert cases==['conditional-list/p90','conditional-list/p99'] and len(cells)==18
    assert all(len(catalogs[c])==1 and len(catalogs[c+'#walker_counts'])==1 for c in cases)
    linked=[]
    for case in cases:
        proc={m:[cells[(case,r,m)]['process_mean_ms'] for r in REPEATS] for m in MODES}
        means={m:sum(proc[m])/3 for m in MODES}
        paired={'base_over_off':[cells[(case,r,'base')]['process_mean_ms']/cells[(case,r,'off')]['process_mean_ms'] for r in REPEATS],
          'adaptive_over_off':[cells[(case,r,'adaptive')]['process_mean_ms']/cells[(case,r,'off')]['process_mean_ms'] for r in REPEATS],
          'adaptive_over_base':[cells[(case,r,'adaptive')]['process_mean_ms']/cells[(case,r,'base')]['process_mean_ms'] for r in REPEATS]}
        linked.append(dict(case_id=case,operations_per_workflow=4,process_means_ms=proc,mode_mean_ms=means,
          paired_repeat_ratios=paired,base_over_off=means['base']/means['off'],adaptive_over_off=means['adaptive']/means['off'],
          adaptive_over_base=means['adaptive']/means['base'],catalog=catalog_refs[case]))
    for m in MODES:
        n=region_modes[m]['activations']; region_modes[m]['observed_insertions_per_activation']=(region_modes[m]['insertions']/n if n else None)
    deep,deep_ref=previous_summary(DEEP_DIR); remaining,remaining_ref=previous_summary(REMAINING_DIR)
    core17=list(deep['per_case'])+list(remaining['per_case']); assert len(core17)==17
    core_by_id={r['case_id']:r for r in core17}; assert len(core_by_id)==17
    # Preserve conditional ports as UNKNOWN suitability; no promotion from correctness or catalog presence.
    combined=[]
    for r in core17:
        new_port=r['case_id'].startswith('conditional-business/')
        if r['case_id'].startswith('deep/'):
            deep_catalog=dict(evidence='existing compact summary records run-time assertion of exactly one SQLBlock per business walker',
                sqlblock_count_per_business_walker=1,sqlregion_count='not recorded in this compact summary',
                catalog_sha256=deep.get('catalog',{}).get('per_case_hashes',{}).get(r['case_id']))
        else:
            deep_catalog=r.get('catalog',{})
        combined.append(dict(section='core17-existing',case_id=r['case_id'],mode_mean_ms=r['mode_mean_ms'],
          base_over_off=r['base_over_off'],adaptive_over_off=r['adaptive_over_off'],adaptive_over_base=r['adaptive_over_base'],
          suitability='UNKNOWN' if new_port else 'not_assessed_here',catalog=deep_catalog))
    for r in linked:
        combined.append(dict(section='linked18-separate',case_id=r['case_id'],mode_mean_ms=r['mode_mean_ms'],
          base_over_off=r['base_over_off'],adaptive_over_off=r['adaptive_over_off'],adaptive_over_base=r['adaptive_over_base'],
          suitability='not_assessed_here',catalog=r['catalog']))
    # CSV: core17 and linked2 stay labeled separately; no pooled19 point.
    csv_path=OUT/'core17-plus-linked2.csv'
    with csv_path.open('x',newline='') as f:
        w=csv.writer(f); w.writerow(['section','case_id','suitability','Off mean ms','Base mean ms','Adaptive mean ms','Base/Off','Adaptive/Off','Adaptive/Base','static catalog walker counts'])
        for r in combined:
            cat=r.get('catalog',{})
            catalog_display=(json.dumps(cat['walkers'],ensure_ascii=False) if 'walkers' in cat else
                ('Deep run assertion: 1 SQLBlock per business walker; SQLRegion count absent from compact summary'
                 if cat.get('sqlblock_count_per_business_walker')==1 else 'not recorded in source compact summary'))
            row=[r['section'],r['case_id'],r['suitability'],r['mode_mean_ms']['off'],r['mode_mean_ms']['base'],r['mode_mean_ms']['adaptive'],
                 r['base_over_off'],r['adaptive_over_off'],r['adaptive_over_base'],catalog_display]
            w.writerow(row)
    with (OUT/'linked18-case-results.csv').open('x',newline='') as f:
        w=csv.writer(f); w.writerow(['case_id','Off process means ms [r0,r1,r2]','Base process means ms [r0,r1,r2]','Adaptive process means ms [r0,r1,r2]',
          'Base/Off paired ratios [r0,r1,r2]','Adaptive/Off paired ratios [r0,r1,r2]','Adaptive/Base paired ratios [r0,r1,r2]',
          'Off mean ms','Base mean ms','Adaptive mean ms','Base/Off','Adaptive/Off','Adaptive/Base'])
        for q in linked:
            row=[q['case_id']]+[json.dumps(q['process_means_ms'][m]) for m in MODES]+[
              json.dumps(q['paired_repeat_ratios'][k]) for k in ('base_over_off','adaptive_over_off','adaptive_over_base')]+[
              q['mode_mean_ms'][m] for m in MODES]+[q['base_over_off'],q['adaptive_over_off'],q['adaptive_over_base']]
            assert len(row)==13; w.writerow(row)
    summary=dict(schema='linked18-plus-existing-core17-compact-v1',linked18_index=dict(path=str(index_path),sha256=sha(raw_index)),
      linked18_status=dict(passed=True,source_after_passed=True,stopped=True,accepted_cells=18,cases=2,repeat_count=3,mode_count=3,
         summary_sha_hashes_verified=18,all_business_oracles_passed=True,no_carry=True),
      estimand='Each case/mode: mean of three evaluation workflow HTTP sums within each process, then mean of three fresh-process points. Pair ratios by repeat. Four requests per workflow; six workflows per process. No request pooling.',
      linked18_cases=linked,linked18_canonical_catalogs=catalog_refs,linked18_actual_native_counters_by_mode=counters,
      linked18_region_observations_by_mode=region_modes,linked18_region_observations_by_cell=per_cell,
      linked18_SQL_SENT_Ready_by_role=sql_roles,linked18_index_bound_summary_refs=summary_refs,
      existing_core17=dict(deep_summary=deep_ref,remaining_summary=remaining_ref,cases=core17),
      consolidated_rows_separate_sections=combined,pooled_19_case_performance=None,
      conditional_port_source_shape_note=dict(path='project-notes/measurements/ttg-conditional-prediction-20261206/source-certificate-shape-note.md',sha256='f4a08d3c273b07bf31a3aba72e9d0773747bb1a4a943731069a31a97b3b59332',scope='Source-shape explanation only; per-walker runtime rejection codes were not captured.'),
      suitability=dict(conditional_business_new5='UNKNOWN; correctness, catalog presence, and this bounded performance run do not establish production suitability.',
        model_accuracy='Not analyzed.'),
      interpretation_limits=['Linked18 and existing core17 are separate; no pooled 19-case estimate.',
        'Static SQLBlock/SQLRegion catalog counts, runtime region traces, native enqueue/completion/publication counters, and SQL SENT/Ready are separate.',
        'Region trace activations and insertions are actual observations; observed insertions/activation is not the model predicted transition mean.',
        'Predicted transition_samples/transition_mean are copied only if present on summary trace records; absence remains null.',
        'Three process repeats use fixed fixtures, not independent fixture draws; no confidence intervals or model-accuracy claims.'])
    (OUT/'summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
    md=['# Core17 与 Linked18：分开汇报','',
      'Linked18只用显式停止index引用的18份summary和其canonical catalog；本脚本拒绝跨root summary（防止carry）。输入要求index/source通过、tunnel退出0、无清理/guard错误。',
      '主指标：每case/mode对每独立进程3个evaluation workflow HTTP总时长取均值，再对3个进程点取均值。每进程6个workflow，每个workflow固定4个业务请求。没有请求池化；Linked18与已有Core17不合并总体点。','',
      '## Linked18', '']
    for q in linked:
        md.append(f"- `{q['case_id']}`：Off/Base/Adaptive = {q['mode_mean_ms']['off']:.3f}/{q['mode_mean_ms']['base']:.3f}/{q['mode_mean_ms']['adaptive']:.3f} ms；Base/Off={q['base_over_off']:.4f}，Adaptive/Off={q['adaptive_over_off']:.4f}，Adaptive/Base={q['adaptive_over_base']:.4f}。")
        for wr in q['catalog']['walkers']:
            md.append(f"  - {wr['walker']}：静态catalog SQLBlock={wr['sqlblock_count']}，SQLRegion={wr['sqlregion_count']}。")
    md += ['', 'Base/Adaptive实际region traces、trace activations/insertions/trained/censored、native job/completion/publication counters及SQL SENT/Ready分别见summary.json；region observed mean按实际insertions/activations定义，不冒充模型预测transition mean。', '',
      '## 已有Core17 compact结果（独立章节）','',
      '以下17行来自既有compact摘要，不与Linked18合并成总体均值。五个conditional-business端口Suitability明确为UNKNOWN；目录条目和迁移正确性不代表适合生产。', '',
      '| Case | Suitability | Base/Off | Adaptive/Off | Adaptive/Base |', '|---|---|---:|---:|---:|']
    for r in core17:
        label='UNKNOWN' if r['case_id'].startswith('conditional-business/') else '未在此处分类'
        md.append(f"| {r['case_id']} | {label} | {r['base_over_off']:.4f} | {r['adaptive_over_off']:.4f} | {r['adaptive_over_base']:.8f} |")
    md += ['', 'OFBiz/Odoo在本组固定fixture中较Off慢；OpenMRS及Keycloak composite walker在本次目录中没有SQLBlock条目。Keycloak attribute有目录覆盖但Base/Off较慢。JDrive的Adaptive/Base=1.05115258（>1.05）保留在表中；不能用合并均值掩盖。静态目录覆盖与实际执行计数分开；无region执行不说明业务模型不准确。', '',
      '新5端口的源形态说明：[source-certificate-shape-note.md](../../ttg-conditional-prediction-20261206/source-certificate-shape-note.md)。这是source-shape解释；没有逐walker runtime rejection code，不据此推断某模型不准确或不适用。', '',
      '三个repeat是固定fixture上的新进程重复，不是独立数据集抽样；不报告置信区间。未进行model-accuracy分析。']
    (OUT/'RESULTS-zh.md').write_text('\n'.join(md)+'\n')
    outputs=['analyze_and_consolidate.py','linked18-case-results.csv','core17-plus-linked2.csv','summary.json','RESULTS-zh.md']
    source_ready_path=OUT/'source-ready-v1.json'; source_ready=json.loads(source_ready_path.read_text())
    manifest=dict(source_only=False,analysis_executed=True,linked18_cells_verified=18,source_ready_receipt=dict(path=str(source_ready_path),sha256=sha(source_ready_path.read_bytes()),data=source_ready),outputs=[dict(path=n,bytes=(OUT/n).stat().st_size,sha256=output_hash(OUT/n)) for n in outputs],
      total_bytes=sum((OUT/n).stat().st_size for n in outputs),linked18_input_path_parameter='--index',
      linked18_raw_sql_read=False,linked18_ledger_read=False,linked18_archive_or_restore_read=False)
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
    assert sum(p.stat().st_size for p in OUT.iterdir() if p.is_file()) <= 2*1024*1024
    print(json.dumps(dict(source_only=False,analysis_executed=True,analyzer=str(Path(__file__).resolve()),
       linked_cells_verified=18,linked_outcome_files_read=True,core17_case_count=17,linked2_reported_separately=True,new5_suitability='UNKNOWN'),ensure_ascii=False))
if __name__=='__main__': main()
