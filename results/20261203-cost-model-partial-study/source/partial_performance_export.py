"""Performance-first partial report: exact accepted saved summaries only.

No ledger/raw/restore/model imports. Predeclared8-workflow/process then3-process
arithmetic; summary-only unavailable SQL counters remain null, not inferred.
"""
import argparse
from collections import Counter,defaultdict
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
from statistics import fmean,median


def read(ref,receipts):
    p=Path(ref['path']);raw=p.read_bytes()
    if sha256(raw).hexdigest()!=ref['sha256']:raise ValueError('SHA mismatch: '+str(p))
    receipts.append(dict(path=str(p),sha256=ref['sha256'],bytes=len(raw)))
    return json.loads(raw)


def write(path,value):
    if path.exists():raise FileExistsError(path)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    return dict(path=str(path.resolve()),sha256=sha256(path.read_bytes()).hexdigest(),bytes=path.stat().st_size)


def run(handoff_ref,out):
    out.mkdir(parents=True,exist_ok=False);receipts=[];h=read(handoff_ref,receipts)
    assert h['passed'] and h['source_after']['passed'] and h['native_jobs']==0
    assert h['stopped']['after']['pg_status']==3 and h['tunnel_exit']==0
    assert h['accepted_cells']==317 and h['whole_policy_cells']==190 and len(h['rows'])==190
    groups=defaultdict(list);processes=[]
    for row in h['rows']:
        assert row['status']=='accepted_formal' and row['track']=='whole_policy'
        d=read(row['summary'],receipts);cell=d['cell']
        assert d['passed'] and d['status']=='accepted_formal' and d['state_verified'] and d['formal_sample']
        assert d['actual_mode_proof']['passed'] and not cell['capture']
        assert (cell['case_id'],cell['mode'],cell['repeat'])==(row['case_id'],row['mode'],row['repeat'])
        phases=defaultdict(list);vectors=[];pid=d['business_process_pid']
        definitions={w['workflow_id']:w for w in cell['workflows']}
        for w in d['workflows']:
            assert w['outcome_status']=='accepted_formal' and w['business_oracle_passed'] and w['process_id']==pid
            reqs=w['business_requests'];ids=[r['request_id'] for r in reqs]
            assert ids==w['declared_business_request_ids']
            assert all(r['response_completed'] and r['drain_status']=='passed' and r['business_oracle_passed'] and not r.get('censored') for r in reqs)
            total=sum(r['total_http_ms'] for r in reqs)
            assert abs(total-w['total_http_ms'])<1e-8*max(1,total)
            definition=definitions[w['workflow_id']]
            vectors.append(dict(workflow_id=w['workflow_id'],phase=w['phase'],total_http_ms=total,
                request_ids=ids,request_http_ms=[r['total_http_ms'] for r in reqs],
                input_stratum=definition.get('decay_input'),source_ref=row['summary']))
            phases[w['phase']].append(vectors[-1])
        assert len(phases['evaluation'])==8 and len(phases['cold'])==1 and len(phases['training'])==cell['W_training']
        p=dict(cell_id=row['cell_id'],case_id=row['case_id'],mode=row['mode'],repeat_id=row['repeat'],
            process_id=pid,model_seed=cell['model_seed'],accuracy_status='not_measured',source_ref=row['summary'],
            source_after_ref=row.get('source_after'),workflow_vectors=vectors,
            phase_points={phase:dict(mean_http_ms=fmean(w['total_http_ms'] for w in ws),
                total_http_ms=sum(w['total_http_ms'] for w in ws),n_workflows=len(ws),
                workflow_http_ms=[w['total_http_ms'] for w in ws]) for phase,ws in phases.items()})
        processes.append(p);groups[(p['case_id'],p['mode'])].append(p)
    process_ref=write(out/'whole-policy-processes.json',dict(schema='ttg-partial-whole-policy-processes-v1',processes=processes))
    whole=[];learning=[]
    for (case,mode),ps in groups.items():
        assert len({p['repeat_id'] for p in ps})==len(ps)
        ps=sorted(ps,key=lambda p:p['repeat_id']);full=len(ps)==3 and {p['repeat_id'] for p in ps}=={0,1,2}
        for phase in ('cold','training','evaluation'):
            values=[p['phase_points'][phase]['mean_http_ms'] for p in ps]
            vector=[dict(process_id=p['process_id'],repeat_id=p['repeat_id'],
                workflow_http_ms=p['phase_points'][phase]['workflow_http_ms']) for p in ps]
            source_refs=[p['source_ref'] for p in ps]
            record=dict(row_id=f'whole:{case}:{mode}:{phase}',case_id=case,policy=mode,mode=mode,
                study_stage='formal',track='whole_policy',phase=phase,unit='ms/workflow',
                estimate=fmean(values) if full else None,partial_descriptive_mean=fmean(values) if not full else None,
                n_processes=len(ps),n_design=3,repeat_ids=[p['repeat_id'] for p in ps],
                process_ids=[p['process_id'] for p in ps],process_request_means=values,
                process_HTTP_totals=[p['phase_points'][phase]['total_http_ms'] for p in ps],
                process_workflow_vectors=vector,process_mean_range=[min(values),max(values)],
                median_process_mean_secondary=median(values) if full else None,
                comparison_eligible=False,percent_vs_off=None,ratio_vs_off=None,paired_repeat_ratios=[],
                weighting='先每进程完整工作流均值，再等权算术平均3次进程重复；Deep每工作流包含全部3个HTTP',
                accuracy_status='not_measured',status='complete' if full else 'partial_process_repetitions',
                reason=None if full else '实际进程数不足预声明C3；主估计与百分比留空',
                SQL_SENT=None,SQL_completed=None,SQL_error=None,SQL_skipped=None,send_Ready=None,
                source_refs=source_refs,process_vectors_ref=process_ref)
            whole.append(record)
            learning.append(dict(row_id='phase:'+record['row_id'],case_id=case,policy=mode,track='whole_policy',
                phase=phase,study_stage='formal',declared_index_bin='entire_declared_phase',metric='HTTP_total_ms',
                estimate=fmean(record['process_HTTP_totals']) if full else None,
                partial_descriptive_mean=fmean(record['process_HTTP_totals']) if not full else None,
                n_processes=len(ps),process_HTTP_totals=record['process_HTTP_totals'],status=record['status'],
                training_HTTP_total_ms=fmean(record['process_HTTP_totals']) if phase=='training' and full else None,
                source_refs=source_refs))
    for r in whole:
        if r['phase']!='evaluation':continue
        off=next((x for x in whole if x['case_id']==r['case_id'] and x['policy']=='off' and x['phase']=='evaluation'),None)
        valid=r['status']=='complete' and off is not None and off['status']=='complete' and r['repeat_ids']==off['repeat_ids']
        r['comparison_eligible']=valid
        if valid:
            assert off['estimate']>0
            r['ratio_vs_off']=r['estimate']/off['estimate'];r['percent_vs_off']=100*(r['ratio_vs_off']-1)
            r['paired_repeat_ratios']=[dict(repeat_id=i,ratio=a/b) for i,a,b in zip(r['repeat_ids'],r['process_request_means'],off['process_request_means'])]
    inventory=[];cohorts=[]
    for coverage in h['coverage']:
        case=coverage['case_id'];n=coverage['accepted_cells']
        inventory.append(dict(row_id='inventory:'+case,case_id=case,study_stage='formal',n_design_cells=coverage['planned_cells'],
            n_accepted_cells=n,status='complete' if n==15 else 'partial' if n else 'not_measured',
            accepted_track_modes=coverage['accepted_track_modes'],reason=None if n==15 else '仅报告实际已接纳的track/mode进程；未执行项不补值',
            source_refs=[handoff_ref]))
        for label in ['observational/probability','randomized/probability','whole_policy/off','whole_policy/always','whole_policy/probability']:
            count=coverage['accepted_track_modes'].get(label,0);track,mode=label.split('/')
            cohorts.append(dict(row_id='coverage:'+case+':'+label,case_id=case,study_stage='formal',track=track,mode=mode,
                phase='all_declared_phases',metric='accepted_process_cells',unit='process',n_design=3,
                n_reached=count,n_processes=count,n_forecast=None,n_label=None,n_censored=None,
                status='complete' if count==3 else 'partial' if count else 'not_measured',source_refs=[handoff_ref]))
    assert len(inventory)==47 and sum(r['n_accepted_cells'] for r in inventory)==317
    assert sum(r['status']=='complete' for r in inventory)==21
    evidence=[handoff_ref,h['authoritative_final_index'],h['plan'],h['canonical_exclusion'],process_ref]
    now=datetime.now(timezone.utc).isoformat()
    export=dict(schema='ttg-accuracy-report-table-export-v1',accepted=True,frozen=True,quiet=True,
        study=dict(partial=True,study_stage='formal',recorded_date=now,
            recorded_date_scope='报告导出时间；原始正式采集日期/版本按摘要与计划保留',
            topology='本地Free-threaded Jac，经SSH连接clarity1独有PostgreSQL',
            planned_cases=47,planned_cells=705,accepted_cells=317,complete_cases=21,
            partial_case='deep/energy_distribution/moderate',
            formal_scope='317/705已接纳进程单元；21完整配置，energy另有2个跨track已接纳单元，其余未测量',
            uncertainty_note='相同固定fixture上的新运行时/模型进程重复；不是独立数据集抽样。C3仅描述均值与范围，不作显著性/95%CI声明。',
            performance_primary='每进程8个完整evaluation工作流HTTP总时延的均值，再等权平均3进程；Deep工作流为3HTTP之和。',
            accuracy_scope='whole_policy为common-only，不测accuracy；obs/RCT结果待独立有界恢复分析。'),
        tables=dict(inventory_rows=inventory,cohort_rows=cohorts,calibration_rows=[],reliability_bins=[],error_rows=[],
            itt_rows=[],score_strata_rows=[],learning_rows=learning,whole_policy_rows=whole,
            evidence_rows=[dict(row_id='process:'+p['cell_id'],case_id=p['case_id'],process_id=p['process_id'],
                mode=p['mode'],repeat_id=p['repeat_id'],source_refs=[p['source_ref']]) for p in processes]),
        section_notes=dict(calibration='性能优先版本：尚未恢复/分析accuracy ledgers；不是零误差。',
            itt='性能优先版本：RCT尚未恢复分析；不从whole-policy差值推断孤立目标效果。',
            SQL='本版仅用原有摘要HTTP数据；未恢复common计数，SQL/Ready留空。',
            partial='energy的2是跨track总单元数，不是任一模式的2次重复；不足C3不报主估计或百分比。'),
        findings=[],pdf_appendix_tables=['inventory_rows','whole_policy_rows'],evidence=evidence)
    export_ref=write(out/'table-export.json',export)
    manifest=write(out/'manifest.json',dict(schema='ttg-partial-performance-export-manifest-v1',export=export_ref,
        process_vectors=process_ref,source=dict(path=str(Path(__file__).resolve()),sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        input_receipts=receipts,whole_policy_cells=190,accepted_cells=317,complete_cases=21,
        no_ledgers_raw_SQL_or_accuracy_scoring=True,analysis_stopped_quiet=True))
    print(json.dumps(dict(export=export_ref,manifest=manifest,whole_rows=len(whole),processes=len(processes)),ensure_ascii=False),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--handoff',type=Path,required=True)
    p.add_argument('--sha256',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    run(dict(path=str(a.handoff.resolve()),sha256=a.sha256),a.output.resolve())
