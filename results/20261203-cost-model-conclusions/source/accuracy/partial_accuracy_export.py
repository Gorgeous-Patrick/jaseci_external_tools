"""Thin report supplement from compact frozen4935 per-case outputs only.

No ledger/process-payload reads, fitting, policy change, or new score cohorts.
Each probability reference retains its OWN exact model/group/cohort columns.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path('/dev/shm/ttg-cost-model-accuracy-20261203-bed03b8a-formal-analysis-partial-v1')
PERFORMANCE = Path('/dev/shm/ttg-cost-model-accuracy-partial-report-20261203-performance-v1/table-export.json')
PERFORMANCE_SHA = 'bfb41195806da35f9839a8efa684e94f9d98175d80c08201312b5deb88d8a724'


def ref(p):
    return dict(path=str(p.resolve()), sha256=sha256(p.read_bytes()).hexdigest())


def read(r):
    p=Path(r['path'])
    assert ref(p)['sha256'] == r['sha256']
    return json.loads(p.read_text())


def save(p, value):
    with p.open('x') as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        stream.write('\n')
    return ref(p)


def run():
    manifest_ref=ref(ROOT/'derived-accuracy-v1/manifest.json')
    manifest=read(manifest_ref)
    assert manifest['passed'] and manifest['accuracy_processes']==127
    export=read(dict(path=str(PERFORMANCE),sha256=PERFORMANCE_SHA))
    tables=export['tables']
    references=[];reasons=[];cases=[]
    for source in manifest['case_analyses']:
        case=read(source);cid=case['case_id'];cases.append(cid)
        for group in case['calibration']:
            for metric in group['metrics']:
                rid='accuracy:'+cid+':'+group['track']+':'+group['phase']+':'+metric['metric']
                common=dict(row_id=rid,case_id=cid,track=group['track'],study_stage=group['stage'],
                    phase=group['phase'],metric=metric['metric'],n_processes=metric['n_clusters'],
                    n_processes_accepted=sum(p['case_id']==cid and p['track']==group['track'] for p in manifest['processes']),
                    n_processes_with_forecasts=len(metric['process_contributions']),
                    status='complete' if metric['n_label'] else 'no_valid_labels',
                    reason=None if metric['n_label'] else 'cold/censored/no eligible forecast-label cohort',
                    source_refs=[source])
                row=dict(metric,**common)
                tables['calibration_rows'].append(row)
                tables['cohort_rows'].append(dict(common,unit='correlated_observation',
                    n_forecast=metric['n_forecast'],n_label=metric['n_label'],
                    n_censored=metric['n_censored'],raw_units_are_independent=False))
                for i,b in enumerate(metric['reliability_bins']):
                    tables['reliability_bins'].append(dict(b,**{
                        'row_id':rid+':bin:'+str(i),'parent_row_id':rid,'case_id':cid,
                        'track':group['track'],'study_stage':group['stage'],'phase':group['phase'],
                        'metric':metric['metric'],'n_processes':b['n_clusters'],'source_refs':[source]}))
                if metric['metric'] in ('native_key_count','native_miss_ms','whole_worker_ms'):
                    tables['error_rows'].append(dict(row,
                        unit='count' if metric['metric']=='native_key_count' else 'ms',
                        residual_basis='forecast_minus_observed',
                        cost_basis={'native_miss_ms':'actual foreground native miss scopes only',
                            'whole_worker_ms':'one actual whole-worker wall per job; no member allocation',
                            'native_key_count':'actual unique native-demand keys, not template activations'}[metric['metric']]))
        for value in case['probability_reference_rows']:
            # Do NOT replace this own-cohort model_brier with the differently
            # grouped metric aggregate above. Cold/censored rows remain null.
            references.append(dict(value,study_stage=value['stage'],source_refs=[source],
                probability_references_are_execution_policies=False))
        for value in case['itt']:
            tables['itt_rows'].append(dict(value,row_id='itt:'+cid+':'+value['phase'],
                study_stage=value['stage'],n_processes=value['n_clusters'],source_refs=[source],
                partial_formal_population=True,individual_gain=None))
        reasons.extend(case['decision_reason_rows'])
        tables['evidence_rows'].append(dict(row_id='accuracy-case:'+cid,case_id=cid,
            study_stage='formal',n_processes=case['actual_processes'],
            track='observational_and_randomized_separate',source_refs=[source]))
    tables['probability_reference_rows']=references
    export['study'].update(accuracy_processes_analyzed=127,accuracy_cases_analyzed=len(cases),
        accuracy_scope='Only accepted observational/RCT original processes; same process clusters across chunks. Whole-policy accuracy not measured.',
        decision_reason_rows=reasons,
        first_score_scope='First preaction forecast flags/revision refs retained in full per-process artifacts. No new score bins or per-workflow causal gain inferred in this supplement.',
        prediction_vs_overhead_scope='Prediction errors and same-cohort constant references are measured here. Marginal model overhead requires separate fixed-action measurement; Probability-minus-Off is not overhead.',
        accuracy_process_manifest=manifest_ref)
    export['section_notes'].update(
        calibration='Exact case/track/phase cohorts; valid observations averaged within original process then equal process macro. Required in-block necessity facts excluded from probabilistic scores.',
        probability_references='Each row uses its own identical valid model-label cohort for model/p0/p0.5/p1. Constants are forecasts, not execution policies. Low rare-event Brier alone is not skill.',
        itt='Workflow ITT keeps all assigned workflow contributions and original process clusters; pooled-stratum overlap only. Missing outcomes stay unresolved. C3 descriptive, no unsupported confidence interval.',
        first_score='Prospective first-focus flags remain in saved per-process outputs. No post-hoc score bins or per-instance causal gain table added.',
        overhead='No model-only overhead estimate from whole-policy differences. Separate fixed-action evidence required.',
        SQL='Common-only190 processes were not restored for SQL accounting; unavailable counters remain null.')
    export['evidence'].append(manifest_ref)
    export['pdf_appendix_tables']+=['calibration_rows','probability_reference_rows','error_rows','itt_rows']
    output=ROOT/'report-supplement-v1';output.mkdir(exist_ok=False)
    saved=save(output/'table-export.json',export)
    receipt=save(output/'manifest.json',dict(passed=True,partial=True,accepted_cells=317,
        planned_cells=705,accuracy_processes=127,accuracy_cases=len(cases),
        source=ref(Path(__file__)),analysis=manifest_ref,
        performance=dict(path=str(PERFORMANCE),sha256=PERFORMANCE_SHA),export=saved,
        no_ledger_or_full_process_reread=True,whole_policy_points_unchanged=True,
        probability_reference_group_cohorts_unchanged=True,
        original_process_clustering_preserved=True))
    print(json.dumps(dict(export=saved,manifest=receipt)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run',action='store_true',required=True)
    parser.parse_args();run()
