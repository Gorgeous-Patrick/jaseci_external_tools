"""Fixed probability references on the EXACT existing model-Brier cohort.

Pure additive saved-table transformation. Constants are not runtime policies.
No fitted baseline, new labels, runtime import, model read, RNG or file access.
Caller supplies the SAME declared split_fields as the model calibration table.
"""
from collections import Counter,defaultdict
from hashlib import sha256
import json
from math import isfinite
from statistics import fmean


METRICS={'necessity','service_if_submitted'}
CONSTANTS=(0.0,0.5,1.0)


def _canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)


def _event_ref(ref,metric):
    if not isinstance(ref,dict) or 'seq' not in ref:
        raise ValueError('Exact prediction event reference required')
    observer=ref['observer_ref']
    if not observer.get('path') or not observer.get('sha256'):
        raise ValueError('Prediction reference must include ledger path/SHA')
    return (observer['path'],observer['sha256'],ref['seq'],metric)


def _finite(value):
    return type(value) in (int,float) and isfinite(value)


def derive_references(score_pairs,predictions,*,split_fields):
    """Append probability_reference_rows without changing original analysis.

    Required dimensions: track, stage, phase, metric. Add case_id and exact
    group_key (or declared source_group/depth) to match accepted group splits.
    All valid observations mean within ORIGINAL process, equal process macro.
    Cold/censored rows remain counted, not filled; constants use no extra labels.
    """
    split_fields=tuple(split_fields)
    allowed={'case_id','track','stage','phase','metric','group_key','target_stats_key',
             'source_group','depth','first_target_preexecution'}
    if (not {'track','stage','phase','metric'}<=set(split_fields)
            or len(set(split_fields))!=len(split_fields) or not set(split_fields)<=allowed):
        raise ValueError('Explicit identical stage/track/phase/metric calibration splits required')
    lookup={}
    for p in predictions:
        if p.get('metric') not in METRICS:continue
        key=_event_ref(p['event_ref'],p['metric'])
        if key in lookup:raise ValueError('Ambiguous actual prediction event/metric')
        lookup[key]=p
    groups={}
    for pair in score_pairs:
        if pair.get('metric') not in METRICS:continue
        p=lookup.get(_event_ref(pair['prediction_ref'],pair['metric']))
        if p is None:raise ValueError('Paired forecast is absent from prediction table')
        for field in ('workflow_id','process_id','case_id'):
            if pair[field]!=p[field]:raise ValueError('Forecast/label scope mismatch')
        for field in ('track','phase','stage'):
            if pair.get(field) is not None and p.get(field) is not None and pair[field]!=p[field]:
                raise ValueError('Forecast/label declared split mismatch')
        if p.get('required_fact') and pair['metric']=='necessity':
            raise ValueError('Known-required facts do not belong in model Brier cohort')
        group_key=p.get('group_key')
        meta=dict(p,**{k:v for k,v in pair.items() if k not in ('group_key',)})
        stage=pair.get('stage',p.get('stage',pair.get('study_stage',p.get('study_stage'))))
        for r in (p,pair):
            if r.get('stage') is not None and r.get('study_stage') is not None and r['stage']!=r['study_stage']:
                raise ValueError('Conflicting stage metadata')
        meta.update(stage=stage,group_key=group_key,
            source_group=group_key.get('source') if group_key else None,
            depth=group_key.get('depth') if group_key else None)
        dimensions={k:meta.get(k) for k in split_fields}
        token=_canonical(dimensions)
        bucket=groups.setdefault(token,dict(dimensions=dimensions,rows=[]))
        valid=pair.get('validity')=='complete'
        if valid:
            probability=pair['forecast'];label=pair['actual'];brier=pair.get('brier')
            if (not _finite(probability) or not 0<=probability<=1 or type(label) is not bool
                    or not _finite(brier) or abs(brier-(probability-int(label))**2)>1e-12):
                raise ValueError('Existing valid model-Brier row is inconsistent')
            if probability!=p.get('point'):raise ValueError('Paired probability differs from actual return')
        bucket['rows'].append((pair,p,valid))
    rows=[]
    for token,bucket in sorted(groups.items()):
        cohort=bucket['rows'];valid=[(r,p) for r,p,ok in cohort if ok]
        by_process=defaultdict(list)
        for r,p in valid:by_process[r['process_id']].append(r)
        process_rows=[]
        for process_id,observations in by_process.items():
            process_rows.append(dict(process_id=process_id,n_label=len(observations),
                model_brier=fmean(r['brier'] for r in observations),
                brier_p0=fmean(int(r['actual'])**2 for r in observations),
                brier_p05=fmean((0.5-int(r['actual']))**2 for r in observations),
                brier_p1=fmean((1-int(r['actual']))**2 for r in observations)))
        values={name:fmean(r[name] for r in process_rows) if process_rows else None
                for name in ('model_brier','brier_p0','brier_p05','brier_p1')}
        dimensions=bucket['dimensions']
        refs=[dict(prediction_ref=r['prediction_ref'],snapshot_ref=r.get('snapshot_ref'),
                   label_ref=r.get('label_ref'),workflow_id=r['workflow_id'],process_id=r['process_id'],
                   included=ok,status=r.get('validity')) for r,p,ok in cohort]
        sources={_canonical(r['prediction_ref']['observer_ref']):r['prediction_ref']['observer_ref']
                 for r,p,ok in cohort}
        rows.append(dict(row_id='probability-reference:'+sha256(token.encode()).hexdigest(),
            **dimensions,study_stage=dimensions.get('stage'),split_fields=list(split_fields),
            **values,n_forecast=len(cohort),n_label=len(valid),n_censored=len(cohort)-len(valid),
            n_processes=len(by_process),process_ids=list(by_process),process_rows=process_rows,
            censor_counts=dict(Counter(r.get('validity') for r,p,ok in cohort if not ok)),
            label_basis='same_existing_valid_model_Brier_prediction_label_pairs',
            weighting='all_valid_observations_within_original_process_then_equal_process_macro',
            paired_cohort_refs=refs,source_refs=list(sources.values()),
            revision_ambiguous_pairs=sum(bool(r.get('revision_ambiguous')) for r,p in valid),
            raw_keys_are_independent_experiments=False,
            status='complete' if valid else 'no_valid_model_Brier_labels',
            reason=None if valid else 'cold_or_censored_same_for_all_four_columns',
            uncertainty=None,skill_score=None,execution_policy_comparison=False))
    return dict(schema='ttg-accuracy-probability-references-v1',probability_reference_rows=rows,
        constants=list(CONSTANTS),hindsight_fitted=False,original_model_analysis_changed=False,
        interpretation='Probability forecast references only, not Off/Always/Skip execution policies; low Brier on rare/all-miss cohorts alone is not predictive skill.')
