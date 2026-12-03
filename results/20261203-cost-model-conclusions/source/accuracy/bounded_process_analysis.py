"""Bounded saved-artifact analysis, one ORIGINAL process at a time.

T3 owns restoration/archives. resolve_ref(ref, process_id=...) returns a verified
local_path + sha256. persist_process(pid, payload) returns passed/process_id and
artifact{path,sha256}. Only after persistence AND fold does release_process run.
No runtime imports, SQL, transport, deletion, live reads or model evaluation.
"""
from collections import Counter,defaultdict
from hashlib import sha256
import importlib.util
import json
from math import fsum,isfinite
from pathlib import Path
from statistics import fmean,median


ROOT=Path('/home/baichuan/jaseci')
C_PATH=ROOT/'project-notes/measurements/ttg-cost-model-accuracy-20261203/chunked-derivatives-checkpoint-v2/chunked_derivatives.py'
R_PATH=ROOT/'project-notes/measurements/ttg-cost-model-accuracy-20261203/probability-reference-checkpoint-v2/probability_references.py'
MEANS=('brier','signed_error_ms','absolute_error_ms','signed_error_count','absolute_error_count')
REF_MEANS=('model_brier','brier_p0','brier_p05','brier_p1')


def _load(path,expected,name):
    if sha256(path.read_bytes()).hexdigest()!=expected:raise ValueError('Frozen source hash mismatch')
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def operators():
    c=_load(C_PATH,'e8943e8ddeee9cfb9a9cc150fc3304f32f9f50e0d3eb22748808c522aaca09f7','_bounded_frozen_chunked')
    r=_load(R_PATH,'2b3fd945e968b32112fbde2361a6398a74bfd008b144bbbc86698bcf6eaf5c7c','_bounded_frozen_references')
    return c,c._analyzer(),r


def _token(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)


class DirectorySink:
    """Optional local streaming JSON writer; not archive transport."""
    def __init__(self,directory):
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True)

    def __call__(self,process_id,payload):
        path=self.directory/('process-'+sha256(_token(process_id).encode()).hexdigest()+'.json')
        temporary=path.with_suffix('.partial')
        if path.exists() or temporary.exists():raise FileExistsError(path)
        digest=sha256();size=0
        with temporary.open('xb') as stream:
            for text in json.JSONEncoder(ensure_ascii=False,allow_nan=False,separators=(',',':')).iterencode(payload):
                raw=text.encode();stream.write(raw);digest.update(raw);size+=len(raw)
        temporary.rename(path)
        return dict(passed=True,process_id=process_id,artifact=dict(path=str(path.resolve()),
                    sha256=digest.hexdigest(),bytes=size))


class LazyLedgers:
    """One canonical SHA cache, shared by eager path fallback and SHA lookup.

    Frozen derive_chunked temporarily retains its prior local document while
    loading the next one. Peak is not promised to be one decoded document:
    allow two largest documents plus ONE process's derived tables.
    """
    def __init__(self,refs,resolver,process_id,on_load=None,max_document_bytes=None):
        self.aliases={};self.resolver=resolver;self.process_id=process_id
        self.on_load=on_load;self.max_document_bytes=max_document_bytes
        self.cached_sha=None;self.cached=None;self.access_receipts=[]
        for ref in refs:
            for alias in (ref['path'],ref['sha256']):
                if alias in self.aliases and self.aliases[alias]['sha256']!=ref['sha256']:
                    raise ValueError('Conflicting original reference alias')
                self.aliases[alias]=ref

    def get(self,key,default=None):
        ref=self.aliases.get(key)
        if ref is None:return default
        if self.cached_sha==ref['sha256']:return self.cached
        self.clear()
        document,access=read_verified(ref,self.resolver,self.process_id,self.max_document_bytes)
        self.access_receipts.append(access)
        if self.on_load:self.on_load(ref,document)
        self.cached_sha=ref['sha256'];self.cached=document
        return document

    def clear(self):self.cached_sha=None;self.cached=None


def read_verified(ref,resolver,process_id,max_document_bytes=None):
    restored=resolver(ref,process_id=process_id)
    if restored.get('sha256')!=ref['sha256']:raise ValueError('Restore receipt SHA mismatch')
    path=Path(restored['local_path']);size=path.stat().st_size
    if max_document_bytes is not None and size>max_document_bytes:
        raise ValueError('Declared single-document byte budget exceeded')
    digest=sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
    if digest.hexdigest()!=ref['sha256']:raise ValueError('Restored bytes SHA mismatch')
    with path.open('rb') as stream:document=json.load(stream)
    return document,dict(original_ref=ref,restored_local_path=str(path),sha256=ref['sha256'],bytes=size)


def _reason_rows(result,decision_ends,reason_map):
    # Only original fields already retained by080ee; never derive a class from
    # timing, hit, error or action alone. Missing map entries stay other.
    seen=defaultdict(set)
    for row in result['predictions']:
        if row.get('decision_id') is not None:
            seen[(row['chunk_ledger_ref']['sha256'],row['decision_id'])].add(
                (row.get('original_action'),row.get('original_reason')))
    rows=[]
    for key,identity in decision_ends.items():
        variants=seen.get(key,set())
        status='conflicting_original_reasons' if len(variants)>1 else 'complete' if variants else 'no_original_forecast_return'
        action,reason=next(iter(variants)) if len(variants)==1 else (None,None)
        rows.append(dict(identity,original_action=action,original_reason=reason,
            category=reason_map.get((action,reason),'other_unclassified') if status=='complete' else status,
            status=status,variants=[dict(action=a,reason=r) for a,r in sorted(variants,key=repr)],
            unit='unique_ledger_SHA_decision_ID'))
    return rows


class Fold:
    def __init__(self):
        self.cal=defaultdict(list);self.refs=defaultdict(list);self.itt=defaultdict(list)
        self.reasons=defaultdict(list);self.whole=defaultdict(list);self.receipts=[]

    def add(self,p,payload,receipt):
        pid=p['process_id'];artifact=receipt['artifact'];self.receipts.append(receipt)
        for group in payload.get('calibration',[]):
            for metric in group['metrics']:
                key=(group['track'],group['stage'],group['phase'],metric['metric'])
                if metric['n_clusters'] not in (0,1):raise ValueError('Fold input is not one original process')
                compact={k:v for k,v in metric.items() if k!='workflow_summaries'}
                self.cal[key].append(dict(process_id=pid,metric=compact,artifact=artifact))
        for row in payload.get('probability_references',{}).get('probability_reference_rows',[]):
            compact={k:v for k,v in row.items() if k not in ('paired_cohort_refs','source_refs','process_rows')}
            self.refs[row['row_id']].append(dict(process_id=pid,row=compact,artifact=artifact))
        for row in payload.get('itt',[]):
            if len(row['process_estimates'])!=1:raise ValueError('ITT input is not one original process')
            key=(row['case_id'],row['stratum_id'],row['track'],row['stage'],row['phase'])
            self.itt[key].append(dict(process_id=pid,row=row,artifact=artifact))
        reason_counts=Counter()
        for row in payload.get('decision_reason_rows',[]):
            key=(row['case_id'],row['track'],row['stage'],row['phase'],row['status'],
                 row['category'],row['original_action'],row['original_reason'])
            reason_counts[key]+=1
        for key,count in reason_counts.items():
            self.reasons[key].append(dict(process_id=pid,artifact=artifact,n_decisions=count))
        if 'whole_policy_process' in payload:
            row=payload['whole_policy_process'];key=(row['case_id'],row['stage'],row['mode'])
            self.whole[key].append(dict(row,artifact=artifact))

    def calibration(self):
        groups={}
        for (track,stage,phase,metric),items in self.cal.items():
            rows=[r['metric'] for r in items]
            means={name:fmean(r[name] for r in rows if r[name] is not None)
                   if any(r[name] is not None for r in rows) else None for name in MEANS}
            bins=[]
            for i in range(max((len(r['reliability_bins']) for r in rows),default=0)):
                bs=[r['reliability_bins'][i] for r in rows]
                bins.append(dict(lower=bs[0]['lower'],upper=bs[0]['upper'],raw_count=sum(b['raw_count'] for b in bs),
                    n_clusters=sum(b['n_clusters'] for b in bs),
                    mean_forecast=fmean(b['mean_forecast'] for b in bs if b['mean_forecast'] is not None)
                        if any(b['mean_forecast'] is not None for b in bs) else None,
                    observed_frequency=fmean(b['observed_frequency'] for b in bs if b['observed_frequency'] is not None)
                        if any(b['observed_frequency'] is not None for b in bs) else None))
            n=sum(r['n_label'] for r in rows)
            micro=[r for r in rows if r['micro_brier'] is not None]
            output=dict(metric=metric,n_forecast=sum(r['n_forecast'] for r in rows),n_label=n,
                n_censored=sum(r['n_censored'] for r in rows),n_clusters=sum(r['n_clusters'] for r in rows),
                **means,reliability_bins=bins,
                micro_brier=fsum(r['micro_brier']*r['n_label'] for r in micro)/sum(r['n_label'] for r in micro) if micro else None,
                micro_rounding='secondary reduction may differ from flat fmean at floating-point rounding only',
                weighting='all_valid_observations_within_process_then_equal_process_mean',
                raw_unit_counts_are_independent=False,uncertainty=None,interval_coverage=None,
                process_contributions=[dict(process_id=r['process_id'],artifact=r['artifact'],
                    n_label=r['metric']['n_label'],**{k:r['metric'][k] for k in MEANS}) for r in items],
                workflow_summary_storage='full original rows in referenced per-process artifacts')
            groups.setdefault((track,stage,phase),[]).append(output)
        return [dict(track=t,stage=s,phase=p,metrics=rows) for (t,s,p),rows in groups.items()]

    def references(self):
        result=[]
        for rid,items in self.refs.items():
            base=items[0]['row'];rows=[r['row'] for r in items]
            keep={k:v for k,v in base.items() if k not in (*REF_MEANS,'n_forecast','n_label','n_censored',
                'n_processes','process_ids','process_rows','censor_counts','paired_cohort_refs','source_refs',
                'revision_ambiguous_pairs','status','reason')}
            means={k:fmean(r[k] for r in rows if r[k] is not None)
                   if any(r[k] is not None for r in rows) else None for k in REF_MEANS}
            n=sum(r['n_label'] for r in rows);censors=Counter()
            for row in rows:censors.update(row['censor_counts'])
            result.append(dict(keep,**means,n_forecast=sum(r['n_forecast'] for r in rows),n_label=n,
                n_censored=sum(r['n_censored'] for r in rows),n_processes=sum(r['n_processes'] for r in rows),
                process_ids=[r['process_id'] for r in items if r['row']['n_label']],
                process_rows=[dict(process_id=r['process_id'],n_label=r['row']['n_label'],
                    **{k:r['row'][k] for k in REF_MEANS}) for r in items if r['row']['n_label']],
                censor_counts=dict(censors),revision_ambiguous_pairs=sum(r['revision_ambiguous_pairs'] for r in rows),
                paired_cohort_refs=[dict(process_id=r['process_id'],artifact=r['artifact'],
                    table='probability_references.probability_reference_rows',row_id=rid) for r in items],
                source_refs=[r['artifact'] for r in items],status='complete' if n else 'no_valid_model_Brier_labels',
                reason=None if n else 'cold_or_censored_same_for_all_four_columns'))
        return result

    def itt_rows(self):
        result=[]
        for (case,stratum,track,stage,phase),items in self.itt.items():
            rows=[r['row'] for r in items];arms={a:sum(r['arm_counts'][a] for r in rows) for a in ('enqueue','skip')}
            contributions=[dict(r['process_estimates'][0],artifact=i['artifact']) for r,i in zip(rows,items)]
            status=('incomplete_itt_outcome' if any(r['n_censored'] for r in rows) else
                    'no_overlap' if not arms['enqueue'] or not arms['skip'] else 'complete')
            result.append(dict(case_id=case,stratum_id=stratum,track=track,stage=stage,phase=phase,
                estimand='skip_minus_enqueue_http_ms',n_design=sum(r['n_design'] for r in rows),
                n_censored=sum(r['n_censored'] for r in rows),n_clusters=len(items),arm_counts=arms,
                estimate=fmean(r['estimate'] for r in contributions) if status=='complete' else None,
                process_estimates=contributions,status=status,uncertainty=None,
                weighting='mean_workflow_within_process_then_equal_process_mean',
                uncertainty_reason='no_predeclared_process_cluster_interval',individual_causal_effects=None))
        return result

    def reason_rows(self):
        result=[];denominators=Counter()
        for key,rows in self.reasons.items():denominators[key[:4]]+=sum(r['n_decisions'] for r in rows)
        for (case,track,stage,phase,status,category,action,reason),rows in self.reasons.items():
            result.append(dict(case_id=case,track=track,stage=stage,phase=phase,status=status,
                category=category,original_action=action,original_reason=reason,n_decisions=sum(r['n_decisions'] for r in rows),
                observed_decision_denominator=denominators[(case,track,stage,phase)],
                n_processes=len({r['process_id'] for r in rows}),unit='unique_ledger_SHA_decision_ID',
                source_refs=list({r['artifact']['sha256']:r['artifact'] for r in rows}.values()),
                original_rows_storage='decision_reason_rows in per-process artifacts'))
        return result


def _whole_process(p,outcomes,original_workflows):
    if p.get('replicate_id') is None or p.get('mode') is None:
        raise ValueError('Whole policy requires predeclared replicate_id and canonical mode')
    phases=[];depths=defaultdict(list)
    originals={w['workflow_id']:w for w in original_workflows}
    for phase in sorted({r['phase'] for r in outcomes}):
        rows=[r for r in outcomes if r['phase']==phase];complete=all(r['outcome_complete'] for r in rows)
        vector=[r['total_http_ms'] for r in rows]
        phases.append(dict(phase=phase,n_design=len(rows),n_complete=sum(r['outcome_complete'] for r in rows),
            workflow_http_ms=vector,mean_http_ms=fmean(vector) if complete else None,
            common_metrics={key:fmean(originals[r['workflow_id']]['common_metrics'][key] for r in rows)
                if complete and all(type(originals[r['workflow_id']].get('common_metrics',{}).get(key)) in (int,float)
                    and isfinite(originals[r['workflow_id']]['common_metrics'][key])
                    and originals[r['workflow_id']]['common_metrics'][key]>=0 for r in rows) else None
                for key in ('SQL_SENT','Ready')}))
        if phase=='evaluation':
            for r in rows:
                if originals[r['workflow_id']].get('input_stratum') is not None:
                    depths[_token(originals[r['workflow_id']]['input_stratum'])].append(r)
    evaluation=next((r for r in phases if r['phase']=='evaluation'),None)
    expected=p.get('evaluation_workflows_expected',8)
    complete=evaluation is not None and evaluation['n_design']==expected and evaluation['n_complete']==expected
    metrics={}
    eval_original=[w for w in original_workflows if w['phase']=='evaluation']
    for key in ('SQL_SENT','Ready'):
        values=[w.get('common_metrics',{}).get(key) for w in eval_original]
        metrics[key]=fmean(values) if complete and all(type(v) in (int,float) and isfinite(v) and v>=0 for v in values) else None
    return dict(case_id=p['case_id'],stage=p.get('stage'),mode=p['mode'],process_id=p['process_id'],
        replicate_id=p['replicate_id'],seed=p.get('seed'),accuracy_status='not_measured',
        primary_http_ms=evaluation['mean_http_ms'] if complete else None,
        status='complete' if complete else 'incomplete_evaluation_workflow_set',
        evaluation_workflows_expected=expected,phases=phases,common_metrics=metrics,
        depth_strata=[dict(input_stratum=json.loads(k),n_workflows=len(rows),
            mean_http_ms=fmean(r['total_http_ms'] for r in rows) if all(r['outcome_complete'] for r in rows) else None)
            for k,rows in depths.items()])


def _whole_rows(groups,expected_repeats,baseline_mode):
    result=[]
    for (case,stage,mode),items in groups.items():
        if len({r['replicate_id'] for r in items})!=len(items):raise ValueError('Duplicate whole-policy repeat')
        complete=len(items)==expected_repeats and all(r['primary_http_ms'] is not None for r in items)
        valid=[r['primary_http_ms'] for r in items if r['primary_http_ms'] is not None]
        result.append(dict(case_id=case,stage=stage,mode=mode,accuracy_status='not_measured',
            n_processes=len(items),n_complete_processes=len(valid),expected_repeats=expected_repeats,
            primary_http_ms=fmean(valid) if complete else None,
            median_process_mean_secondary=median(valid) if complete else None,
            observed_process_mean_range=[min(valid),max(valid)] if valid else None,
            process_rows=items,status='complete' if complete else 'incomplete_process_repetitions',
            common_metrics={k:fmean(r['common_metrics'][k] for r in items)
                if complete and all(r['common_metrics'][k] is not None for r in items) else None for k in ('SQL_SENT','Ready')},
            depth_strata=[],uncertainty=None,unit='ms_per_complete_workflow_all_operations_summed'))
    for row in result:
        baseline=next((r for r in result if r['case_id']==row['case_id'] and r['stage']==row['stage'] and r['mode']==baseline_mode),None)
        a=row['primary_http_ms'];b=baseline['primary_http_ms'] if baseline else None
        ratio=a/b if a is not None and b is not None and b>0 else None
        row.update(primary_ratio_to_Off=ratio,percent_change_to_Off=100*(ratio-1) if ratio is not None else None,
            paired_repeat_ratios=[])
        off_repeats={r['replicate_id']:r for r in baseline['process_rows']} if baseline else {}
        for r in row['process_rows']:
            off=off_repeats.get(r['replicate_id']);v=off['primary_http_ms'] if off else None
            row['paired_repeat_ratios'].append(dict(replicate_id=r['replicate_id'],
                ratio=r['primary_http_ms']/v if r['primary_http_ms'] is not None and v is not None and v>0 else None))
        strata={_token(s['input_stratum']) for r in row['process_rows'] for s in r['depth_strata']}
        for key in sorted(strata):
            values=[next((s['mean_http_ms'] for s in r['depth_strata'] if _token(s['input_stratum'])==key),None)
                    for r in row['process_rows']]
            row['depth_strata'].append(dict(input_stratum=json.loads(key),process_means=values,
                primary_http_ms=fmean(values) if len(values)==expected_repeats and None not in values else None))
    for row in result:
        baseline=next((r for r in result if r['case_id']==row['case_id'] and r['stage']==row['stage'] and r['mode']==baseline_mode),None)
        for s in row['depth_strata']:
            off=next((v for v in baseline['depth_strata'] if v['input_stratum']==s['input_stratum']),None) if baseline else None
            b=off['primary_http_ms'] if off else None;a=s['primary_http_ms']
            s['ratio_to_Off']=a/b if a is not None and b is not None and b>0 else None
    return result


def analyze_bounded(index,resolve_ref,persist_process,*,release_process=None,
                    reference_split_fields=('case_id','track','stage','phase','metric','group_key'),
                    max_document_bytes=None,reason_map=None,expected_repeats=3,baseline_mode='off'):
    C,A,R=operators();fold=Fold();seen=set();physical_models=set()
    for declared_process in index['processes']:
        p=dict(declared_process,stage=declared_process.get('stage',index.get('stage')))
        pid=p['process_id']
        if pid in seen:raise ValueError('Duplicate original process cluster')
        seen.add(pid);access=[];lazy=None
        if type(p.get('capture_accuracy')) is not bool:raise ValueError('Declare accuracy capture scope explicitly')
        try:
            if p['capture_accuracy']:
                manifest_ref=p.get('chunk_manifest');manifest=None;ends={}
                if manifest_ref is not None:
                    manifest,receipt=read_verified(manifest_ref,resolve_ref,pid,max_document_bytes);access.append(receipt)
                    model=_token(manifest['process_identity'])
                    if model in physical_models:raise ValueError('One physical model relabelled as multiple processes')
                    physical_models.add(model)
                    workflows={w['workflow_id']:w for w in p['workflows']}
                    def loaded(ref,doc):
                        for e in doc['events']:
                            if e['kind']!='decision_end':continue
                            context=A.decode(e.get('request')) or {};wid=context.get('workflow_id')
                            w=workflows.get(wid)
                            if w is None:continue
                            receipt=next((r for r in w['business_requests'] if r['request_id']==context.get('request_id')),None)
                            if receipt is None or context.get('server_generation',context.get('generation'))!=receipt['server_generation']:continue
                            did=A._decision_id(e)
                            if did is None:raise ValueError('Actual decision has no identity')
                            ends[(ref['sha256'],did)]=dict(case_id=p['case_id'],process_id=pid,track=p['track'],
                                stage=w.get('stage',p.get('stage',index.get('stage'))),phase=w['phase'],workflow_id=wid,
                                decision_ref=dict(ledger_sha256=ref['sha256'],local_id=did))
                    lazy=LazyLedgers([r['ledger'] for r in manifest['chunks']],resolve_ref,pid,loaded,max_document_bytes)
                payload=C.derive_chunked(dict(processes=[p],analysis_scope=index.get('analysis_scope'),stage=index.get('stage')),
                    {manifest_ref['sha256']:manifest} if manifest_ref else {},lazy or {})
                if lazy:access.extend(lazy.access_receipts)
                payload['probability_references']=R.derive_references(payload['score_pairs'],payload['predictions'],split_fields=reference_split_fields)
                payload['decision_reason_rows']=_reason_rows(payload,ends,reason_map or {})
                payload['accuracy_status']='captured' if all(r['status']=='complete' for r in payload['captures']) else 'capture_invalid'
                if payload['accuracy_status']=='capture_invalid':
                    for row in payload['decision_reason_rows']:
                        row.update(status='capture_invalid',category='unclassified_capture_invalid')
            else:
                if any(w.get('assignment') is not None for w in p['workflows']):
                    raise ValueError('Assigned randomized workflows cannot be relabelled whole-policy common-only')
                outcomes=[A._outcome(dict(w,process_id=pid,case_id=p['case_id'],observer=None)) |
                    dict(track=p['track'],stage=w.get('stage',p.get('stage',index.get('stage'))),
                         input_stratum=w.get('input_stratum'),common_metrics=w.get('common_metrics',{})) for w in p['workflows']]
                payload=dict(schema='ttg-whole-policy-common-only-process-v1',accuracy_status='not_measured',
                    workflow_outcomes=outcomes,whole_policy_process=_whole_process(p,outcomes,p['workflows']))
            payload['original_process_id']=pid;payload['restored_access_receipts']=access
            persisted=persist_process(pid,payload)
            if (persisted.get('passed') is not True or persisted.get('process_id')!=pid
                    or not persisted.get('artifact',{}).get('path') or not persisted['artifact'].get('sha256')):
                raise ValueError('Process output lacks verified persistence receipt')
            fold.add(p,payload,persisted)
            if lazy:lazy.clear()
            del payload
            if release_process:release_process(pid,access,persisted)
        finally:
            if lazy:lazy.clear()
    return dict(schema='ttg-bounded-process-analysis-v1',analysis_scope=index.get('analysis_scope'),
        inventory=index.get('inventory',[]),process_artifacts=fold.receipts,calibration=fold.calibration(),
        probability_reference_rows=fold.references(),itt=fold.itt_rows(),decision_reason_rows=fold.reason_rows(),
        whole_policy_rows=_whole_rows(fold.whole,expected_repeats,baseline_mode),
        memory_scope='one original process output plus bounded ledger cache; no all-study raw/score tables',
        whole_policy_accuracy='not_measured',original_process_clustering_preserved=True,
        posterior_bounds_are_process_confidence_intervals=False,no_individual_causal_gain_claim=True)
