"""Saved-ledger-only accuracy derivatives. No runtime, SQL, clocks or RNG.

The caller supplies a declared workflow index and CLOSED observer documents.
`derive(index, ledgers_by_ref)` never opens files. The CLI opens only explicitly
named observer refs, verifies their bytes, and writes a new result. Forecasts
are actual intercepted returns; no estimate is recomputed offline.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import fmean


SCHEMA = 'ttg-cost-model-accuracy-derivatives-v1'
OBSERVER_SCHEMA = 'ttg-cost-model-accuracy-observer-v1'


def decode(value):
    """Decode recorded values without reconstructing live keys/classes.

    UUID/class/container type tags stay explicit: equal-looking display labels
    cannot collapse exact identities. Dataclasses become named field records.
    """
    if value is None:
        return None
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError('Expected observer typed value')
    tag = value[0]
    if tag == 'none':
        return None
    if tag in ('str', 'bool', 'int', 'float'):
        return value[1]
    if tag in ('uuid', 'class'):
        return {'__type__': tag, 'value': value[1]}
    if tag == 'dict':
        return {k: decode(v) for k, v in value[1]}
    if tag in ('tuple', 'list', 'set', 'frozenset'):
        return {'__type__': tag, 'items': [decode(v) for v in value[1]]}
    if tag in ('TargetKey', 'TargetObservation', 'PairObservation', 'BetaEstimate',
               'TimingSummary', 'TargetEstimate', 'PairEstimate', 'Decision'):
        return {'__type__': tag, **{k: decode(v) for k, v in value[1]}}
    raise ValueError('Unsupported typed tag: ' + str(tag))


def _items(value):
    return value.get('items', []) if isinstance(value, dict) else []


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _number(value):
    return type(value) in (int, float) and isfinite(value) and value >= 0


def _ref_key(ref):
    return ref['sha256'] if ref.get('sha256') else ref['path']


def _decision_id(event):
    a, b = event.get('decision_id'), event.get('values', {}).get('decision_id')
    if a is not None and b is not None and a != b:
        raise ValueError('Top-level/action decision ID mismatch')
    return a if a is not None else b


class _Ledger:
    def __init__(self, ref, data):
        self.ref = ref
        if data.get('schema') != OBSERVER_SCHEMA or data.get('closed') is not True:
            raise ValueError('Expected a closed observer ledger')
        self.pid = data['observer_process_pid']
        self.capture_valid = (data.get('integrity', {}).get('passed') is True
                              and not data['integrity'].get('dropped')
                              and not data['integrity'].get('errors'))
        self.keys = {r['id']: r['typed'] for r in data.get('keys', [])}
        self.snapshots = {r['id']: decode(r['value']) for r in data.get('snapshots', [])}
        self.events, self.decisions = [], {}
        last = 0
        for raw in data.get('events', []):
            if type(raw.get('seq')) is not int or raw['seq'] <= last:
                raise ValueError('Nonmonotone observer sequence')
            last = raw['seq']
            if raw.get('observer_process_pid') != self.pid:
                raise ValueError('Observer PID mismatch')
            event = dict(raw, decision_id=_decision_id(raw), context=decode(raw.get('request')) or {})
            self.events.append(event)
            if event['kind'] in ('decision_begin', 'decision_end'):
                did = event['decision_id']
                if not did:
                    raise ValueError('Decision event has no exact decision ID')
                self.decisions.setdefault(did, {})[event['kind']] = event
        for did, pair in self.decisions.items():
            begin, end = pair.get('decision_begin'), pair.get('decision_end')
            if not begin or not end:
                continue  # original exceptions remain censored, never fabricated
            if begin['seq'] >= end['seq'] or begin['context'] != end['context']:
                raise ValueError('Decision scope/order mismatch')
            if begin['values'].get('bound') != end['values'].get('bound'):
                raise ValueError('Bound instance changed within decision')

    def event_ref(self, event):
        return {'observer_ref': self.ref, 'seq': event['seq']}

    def snapshot(self, identifier):
        if identifier not in self.snapshots:
            raise ValueError('Missing snapshot: ' + str(identifier))
        return self.snapshots[identifier]

    def request_matches(self, event, workflow):
        context = event['context']
        if context.get('workflow_id') not in (None, workflow['workflow_id']):
            return False
        rid = context.get('request_id')
        receipt = next((r for r in workflow['business_requests'] if r['request_id']==rid), None)
        if receipt is None:
            return False  # a declared but unissued operation is not an actual scope
        if 'server_generation' not in receipt:
            raise ValueError('Actual receipt requires server_generation')
        if context.get('server_generation',context.get('generation')) != receipt['server_generation']:
            return False
        client_pid = receipt.get('client_process_pid',workflow.get('client_process_pid'))
        return client_pid is None or context.get('client_process_pid') == client_pid

    def validate_pid(self, workflow):
        for source in [workflow,*workflow['business_requests']]:
            for field in ('observer_process_pid','server_process_pid','business_process_pid'):
                if source.get(field) is not None and source[field] != self.pid:
                    raise ValueError('Declared observer/server PID mismatch')


def _outcome(workflow):
    for field in ('workflow_id', 'process_id', 'case_id', 'phase', 'status',
                  'declared_business_request_ids', 'business_requests', 'observer'):
        if field not in workflow:
            raise ValueError('Missing workflow field: ' + field)
    declared = workflow['declared_business_request_ids']
    if not declared or len(declared) != len(set(declared)):
        raise ValueError('Explicit unique declared business request IDs required')
    receipts = workflow['business_requests']
    ids = [r['request_id'] for r in receipts]
    if len(ids) != len(set(ids)) or not set(ids) <= set(declared):
        raise ValueError('Duplicate/undeclared business request receipt')
    complete = (workflow['status'] == 'complete' and set(ids) == set(declared)
                and all(r.get('status') == 'complete' and _number(r.get('http_ms'))
                        for r in receipts))
    total = sum(r['http_ms'] for r in receipts) if complete else None
    supplied = workflow.get('total_http_ms')
    if supplied is not None and (total is None or not _number(supplied)
            or abs(total-supplied) > 1e-8 * max(1, total)):
        raise ValueError('Total HTTP must equal complete declared workflow sum')
    return {k: workflow.get(k) for k in ('workflow_id', 'process_id', 'case_id',
            'stratum_id', 'phase', 'assignment')} | dict(
        declared_operations=len(declared), completed_operations=sum(
            r.get('status') == 'complete' for r in receipts),
        outcome_complete=complete, total_http_ms=total,
        drain_ms=workflow.get('drain_ms'), phase_span_ms=workflow.get('phase_span_ms'),
        failure_status=None if complete else workflow['status'],
        evidence_refs=workflow.get('evidence_refs', []),
        status='complete' if complete else 'incomplete_itt_outcome')


def _stamp(event):
    v = event['values']
    return {k: v.get(k) for k in ('engine_id', 'revision_start', 'revision_end',
        'count_revision_start', 'count_revision_end', 'active_start', 'active_end',
        'revision_ambiguous', 'overlapping_mutation')}


def _identity(workflow, ledger, event):
    c = event['context']
    return {k: workflow.get(k) for k in ('workflow_id', 'process_id', 'case_id',
            'stratum_id', 'phase')} | dict(observer_ref=ledger.ref,
        observer_process_pid=ledger.pid, request_id=c.get('request_id'),
        server_generation=c.get('server_generation', c.get('generation')),
        client_process_pid=c.get('client_process_pid'), decision_id=event['decision_id'],
        event_ref=ledger.event_ref(event), seq=event['seq'])


def _forecast_rows(workflow, ledger, events):
    rows = []
    for e in events:
        v = e['values']
        if e['kind'] not in ('forecast_return', 'native_count_forecast'):
            continue
        row = _identity(workflow, ledger, e) | _stamp(e)
        pair = ledger.decisions.get(e['decision_id'], {})
        begin, end = pair.get('decision_begin'), pair.get('decision_end')
        bound = begin['values'].get('bound') if begin else None
        summary = decode(end['values'].get('policy_summary')) if end else None
        row.update(instance_id=bound.get('instance_id') if bound else None,
            target_stats_key=bound.get('stats_key') if bound else None,
            required_fact=False, composite_atomic_revision=False,
            gross_saving_ms=summary.get('expected_saving_ms') if summary else None,
            worker_cost_ms=summary.get('worker_cost_ms') if summary else None,
            net_benefit_ms=summary.get('expected_benefit_ms') if summary else None,
            original_action=summary.get('action') if summary else None,
            original_reason=summary.get('reason') if summary else None)
        if e['kind'] == 'native_count_forecast':
            n, mean = _items(decode(v['result']))
            row.update(metric='native_key_count', group_key=decode(v['key']), point=mean,
                sample_count=n, lower=None, upper=None, basis='actual_count_helper_return',
                snapshot_ref=None, group_key_ref={'typed': v['key']})
            rows.append(row)
            continue
        args = _items(decode(v['arguments']))
        snap = ledger.snapshot(v['result'])
        row.update(method=v['method'], snapshot_ref={'observer_ref': ledger.ref, 'id': v['result']},
                   group_key=args[0] if args else None,
                   group_key_ref={'typed': v['arguments'][1][0]} if args else None,
                   returned_value=snap)
        key = row['group_key'] or {}
        if v['method'] == 'estimate':
            is_depth = 'native_first_chain' in _items(key.get('history'))
            is_block_service = 'sql_block_service_given_native_demand' in _items(key.get('history'))
            components = [('necessity', snap['need'])] if is_depth else []
            if is_block_service:
                components += [('service_if_submitted', snap['joint'])]
            components += [('native_miss_ms', snap['native_miss_ms'])]
            if key.get('source') == '__block_cost__':
                components = [('whole_worker_ms', snap['speculative_ms'])]
            for metric, estimate in components:
                rows.append(row | dict(metric=metric,
                    point=estimate.get('probability', estimate.get('mean')),
                    lower=estimate.get('lower'), upper=estimate.get('upper'),
                    sample_count=estimate['samples'],
                    basis='model_posterior' if 'probability' in estimate else 'observed_timing_mean',
                    predictive_interval=None))
        elif v['method'] == 'estimate_need' and 'native_first_chain' in _items(key.get('history')):
            rows.append(row | dict(metric='necessity', point=snap['probability'],
                lower=snap['lower'], upper=snap['upper'], sample_count=snap['samples'],
                basis='model_posterior', predictive_interval=None))
        else:
            rows.append(row | dict(metric='decision_return', point=snap.get('probability'),
                lower=None, upper=None, sample_count=None, basis='actual_return',
                predictive_interval=None))
    # Freeze the FIRST focus decision once per workflow/template. A skipped
    # action still closes that prospective decision; later new groups are not
    # promoted to prospective merely because no job was executed.
    first_decision, instance_targets, first_action, first_submission = {}, {}, {}, {}
    assignment = workflow.get('assignment')
    focus = assignment['target_stats_key'] if assignment else None
    for e in events:
        v=e['values']
        if e['kind']=='decision_begin' and v.get('bound'):
            b=v['bound']; target=b['stats_key']
            instance_targets[b['instance_id']]=target
            if focus is None or focus==target:
                first_decision.setdefault(target,e['decision_id'])
        elif e['kind']=='evaluation_block_action' and v.get('focus'):
            first_action.setdefault(v['stats_key'],e['seq'])
        elif e['kind']=='feedback' and v.get('method')=='submitted' and v.get('stage')=='after':
            instance=decode(v['job'].get('sql_block_instance_id'))
            if instance in instance_targets:
                first_submission.setdefault(instance_targets[instance],e['seq'])
    seen = set()
    for row in rows:
        target=row.get('target_stats_key')
        key = (target,row['metric'], _canonical(row['group_key']))
        row['first_target_preexecution'] = (target is not None and key not in seen
            and row['decision_id']==first_decision.get(target)
            and row['seq'] < min(first_action.get(target,float('inf')),
                                 first_submission.get(target,float('inf'))))
        seen.add(key)
        row['forecast_status'] = ('cold_no_forecast' if row['point'] is None else
                                  'revision_ambiguous' if row['revision_ambiguous'] else 'complete')
        row['interval_kind'] = 'model_posterior_bounds' if row['basis'] == 'model_posterior' else None
    return rows


def _actions(workflow, ledger, events):
    rows = []
    for e in events:
        if e['kind'] != 'evaluation_block_action':
            continue
        v = e['values']
        pair = ledger.decisions.get(e['decision_id'], {})
        end = pair.get('decision_end')
        if not end or end['seq'] >= e['seq']:
            raise ValueError('Action has no preceding exact inner decision')
        bound = end['values'].get('bound') or {}
        if v.get('instance_id') != bound.get('instance_id') or v.get('stats_key') != bound.get('stats_key'):
            raise ValueError('Action bound identity mismatch')
        if e['context'] != end['context']:
            raise ValueError('Action request/generation mismatch')
        assignment = v.get('assignment', {})
        declared = workflow.get('assignment')
        if declared and any(assignment.get(k) != declared.get(k) for k in
                            ('admit', 'propensity_admit', 'target_stats_key')):
            raise ValueError('Workflow/action assignment mismatch')
        rows.append(_identity(workflow, ledger, e) | dict(
            instance_id=v['instance_id'], assigned_admit=v.get('assigned_admit'),
            propensity_admit=assignment.get('propensity_admit'), eligible_at_hook=v.get('eligible_at_hook'),
            effective_admit=v.get('effective_admit'), focus_match=v.get('focus'),
            original_model_action=v.get('original_model_action'),
            noncompliance_reason=v.get('reason') if v.get('assigned_admit') != v.get('effective_admit') else None))
    return rows


def _labels(workflow, ledger, events):
    records, submitted, worker, hit_proofs, first_demand = {}, {}, {}, {}, {}
    record_decisions, instance_decisions, publications = {}, {}, {}
    complete = None
    issues = []
    for e in events:
        v = e['values']
        if e['kind'] == 'decision_end':
            bound = v.get('bound')
            if bound:
                instance_decisions.setdefault(bound['instance_id'], e['decision_id'])
            for r in v.get('records', []):
                record_decisions.setdefault(r['record_id'], e['decision_id'])
        if e['kind'] != 'feedback':
            continue
        for r in v.get('records', []):
            if r['cache_key'] not in ledger.keys:
                raise ValueError('Opportunity full key definition missing')
            prior = records.get(r['record_id'])
            if prior and any(prior[k] != r[k] for k in ('cache_key', 'epoch', 'stat_key')):
                raise ValueError('Opportunity identity changed')
            records[r['record_id']] = r
            if r.get('demand') is not None:
                first_demand.setdefault(r['record_id'], ledger.event_ref(e))
        if v.get('stage') != 'after':
            continue
        method = v['method']
        if method == 'submitted':
            job = {k: decode(x) for k, x in v['job'].items()}
            jid = job['job_id']
            submitted[jid] = dict(event=e, records={r['record_id'] for r in v['records']},
                                  instance_id=job.get('sql_block_instance_id'))
        elif method == 'result':
            value = {k: decode(x) for k, x in v.get('result', {}).items()}
            elapsed = value.get('profile_worker_ms')
            if elapsed is not None:
                if not _number(elapsed):
                    raise ValueError('Invalid whole worker wall')
                jid = v['job_id']
                if jid in worker and worker[jid]['actual_value'] != elapsed:
                    raise ValueError('Conflicting repeated whole worker result')
                worker[jid] = _identity(workflow, ledger, e) | dict(metric='whole_worker_ms',
                    unit='job', actual_value=elapsed, job_ref=jid,
                    instance_id=submitted.get(jid, {}).get('instance_id'),
                    validity='complete', censor_reason=None, scalar_basis='whole_worker_wall_once_per_job')
        elif method == 'hit':
            for r in v['records']:
                if r.get('timely') is True and v['actual_hit_key'] in r['published_keys']:
                    hit_proofs[r['record_id']] = ledger.event_ref(e)
        elif method == 'published':
            for r in v['records']:
                if r.get('published') is not None and set(r['published_keys']) & set(v['actual_put_keys']):
                    publications[r['record_id']] = ledger.event_ref(e)
        elif method == 'close':
            complete = v.get('complete') is True
            if v.get('observer_scope_errors'):
                issues.append('native_feedback_error')
    labels = []
    unique = set()
    for rid, r in records.items():
        key = (r['epoch'], r['cache_key'])
        if key in unique:
            continue  # structural aliases never duplicate the exact demand
        unique.add(key)
        jobs = [j for j, s in submitted.items() if rid in s['records'] or
                r.get('block_instance') is not None and s['instance_id'] == r['block_instance']]
        demanded = r.get('demand') is not None
        actual, reason = None, None
        if not jobs:
            reason = 'unsubmitted_potential_unknown'
        elif not demanded:
            reason = 'target_not_reached' if complete else 'scope_incomplete'
        elif r.get('timely') is True:
            if (rid in hit_proofs and rid in publications
                    and r.get('demand_clock') == 'lookup'
                    and _number(r.get('published')) and r['published'] < r['demand']):
                actual = True
            else:
                reason = 'missing_exact_cache_return_provenance'
        elif r.get('timely') is False:
            actual = False  # actual native demand while executed; coverage may be unknown
        else:
            reason = 'service_censored'
        if issues:
            actual, reason = None, 'native_feedback_error'
        base = {k: workflow.get(k) for k in ('workflow_id', 'process_id', 'case_id', 'stratum_id', 'phase')}
        did = record_decisions.get(rid, instance_decisions.get(r.get('block_instance')))
        begin = ledger.decisions.get(did, {}).get('decision_begin')
        context = begin['context'] if begin else {}
        base.update(observer_ref=ledger.ref, observer_process_pid=ledger.pid,
            request_id=context.get('request_id'),
            server_generation=context.get('server_generation',context.get('generation')),
            decision_id=did, group_key=ledger.snapshot(r['stat_key']),
            group_key_ref={'observer_ref': ledger.ref, 'id': r['stat_key']},
            record_id=rid, epoch=r['epoch'], cache_key_ref={'observer_ref': ledger.ref,'id':r['cache_key']},
            instance_id=r.get('block_instance'), member_ids=r.get('member_ids', []),
            submitted=bool(jobs), job_refs=jobs, first_demand_ref=first_demand.get(rid),
            publication_ref=publications.get(rid), cache_return_ref=hit_proofs.get(rid),
            validity_basis='captured_actual_hooks_and_production_epoch_guard')
        labels.append(base | dict(metric='service_if_submitted', unit='unique_epoch_cache_key',
            actual_value=actual, validity='complete' if actual is not None else 'label_censored',
            censor_reason=reason,
            actual_policy_service=(bool(r.get('timely')) if r.get('timely') is not None else
                                   False if demanded and not jobs else None)))
        native = r.get('native_ms')
        labels.append(base | dict(metric='native_miss_ms', unit='unique_epoch_cache_key',
            actual_value=native if _number(native) and r.get('timely') is not True and not issues else None,
            validity='complete' if _number(native) and r.get('timely') is not True and not issues else 'label_censored',
            scalar_basis='native_miss_wall_per_unique_key',
            censor_reason=None if _number(native) and r.get('timely') is not True and not issues else 'unobserved_native_miss'))
    labels.extend(worker.values())
    for e in events:
        v = e['values']
        if e['kind'] == 'observation_applied' and v['method'] == 'observe':
            args = _items(decode(v['arguments']))
            key, obs = args[:2]
            if 'native_first_chain' not in _items(key.get('history')):
                continue  # semantic known-required need is NOT a calibration trial
            needed = obs.get('needed')
            valid = type(needed) is bool and (needed or obs.get('scope_complete') is True)
            labels.append(_identity(workflow, ledger, e) | dict(metric='necessity',
                unit='native_first_chain_depth', group_key=key, actual_value=needed if valid else None,
                validity='complete' if valid else 'label_censored',
                censor_reason=None if valid else 'incomplete_native_chain',
                scalar_basis='actual_native_first_chain_not_worker_construction'))
        elif e['kind'] == 'native_count_write':
            labels.append(_identity(workflow, ledger, e) | dict(metric='native_key_count',
                unit='sealed_completed_block_group', group_key=decode(v['key']),
                actual_value=v['actual_count'], validity='complete', censor_reason=None,
                scalar_basis='sealed_completed_unique_native_keys'))
    return labels


def _score_pairs(predictions, labels):
    pairs = []
    for label in labels:
        candidates = [p for p in predictions if p['metric'] == label['metric']
            and (label.get('group_key') == p.get('group_key') if 'group_key' in label else
                 label.get('instance_id') == p.get('instance_id'))
            and (label.get('seq') is None or p['seq'] < label['seq'])]
        if label.get('instance_id') is not None:
            candidates = [p for p in candidates if p.get('instance_id') == label['instance_id']]
        if label.get('request_id') is not None:
            candidates = [p for p in candidates if p.get('request_id') == label['request_id']
                          and p.get('server_generation') == label.get('server_generation')]
        if label.get('engine_id') is not None:
            candidates = [p for p in candidates if p.get('engine_id') == label['engine_id']]
        if label.get('decision_id'):
            candidates = [p for p in candidates if p['decision_id'] == label['decision_id']]
        if not candidates:
            continue
        # First actual forecast is prospective; later estimates remain in the
        # prediction table, not substituted after seeing the actual outcome.
        p = min(candidates, key=lambda r:r['seq'])
        point, actual = p['point'], label['actual_value']
        numeric = point is not None and actual is not None
        binary = label['metric'] in ('service_if_submitted', 'necessity')
        if binary and point is not None and not 0 <= point <= 1:
            raise ValueError('Invalid recorded probability')
        pairs.append(dict(workflow_id=label['workflow_id'], process_id=label['process_id'],
            case_id=label['case_id'], stratum_id=label.get('stratum_id'),
            metric=label['metric'], prediction_ref=p['event_ref'], snapshot_ref=p['snapshot_ref'],
            label_ref=label.get('event_ref', label.get('first_demand_ref')),
            forecast=point, actual=actual, sample_count=p['sample_count'],
            first_target_preexecution=p['first_target_preexecution'],
            revision_ambiguous=p['revision_ambiguous'],
            validity='complete' if numeric else 'cold_no_forecast' if point is None else 'label_censored',
            brier=(point-int(actual))**2 if numeric and binary else None,
            signed_error_count=point-actual if numeric and label['metric']=='native_key_count' else None,
            absolute_error_count=abs(point-actual) if numeric and label['metric']=='native_key_count' else None,
            signed_error_ms=point-actual if numeric and not binary and label['metric'].endswith('_ms') else None,
            absolute_error_ms=abs(point-actual) if numeric and not binary and label['metric'].endswith('_ms') else None,
            scalar_basis=label.get('scalar_basis'), predictive_interval_coverage=None))
    return pairs


def _itt(outcomes):
    strata = defaultdict(list)
    for row in outcomes:
        assignment = row.get('assignment')
        if assignment is None:
            continue
        if not row.get('stratum_id'):
            raise ValueError('Randomized workflow requires stratum_id')
        if (type(assignment.get('admit')) is not bool
                or not _number(assignment.get('propensity_admit'))
                or not 0 < assignment['propensity_admit'] < 1
                or assignment.get('generated_before_http') is not True):
            raise ValueError('Valid pre-HTTP assignment provenance/positivity required')
        strata[(row['case_id'], row['stratum_id'], row['phase'])].append(row)
    result = []
    for (case, stratum, phase), rows in strata.items():
        arms = Counter(r['assignment']['admit'] for r in rows)
        processes = defaultdict(list)
        for r in rows:
            a, p, y = r['assignment']['admit'], r['assignment']['propensity_admit'], r['total_http_ms']
            processes[r['process_id']].append(None if y is None else (-y/p if a else y/(1-p)))
        process_rows = [dict(process_id=pid, n_design=len(vals), n_censored=vals.count(None),
            estimate=fmean(vals) if None not in vals else None) for pid, vals in processes.items()]
        status = ('incomplete_itt_outcome' if any(r['total_http_ms'] is None for r in rows)
                  else 'no_overlap' if not arms[True] or not arms[False] else 'complete')
        estimate = fmean(r['estimate'] for r in process_rows) if status == 'complete' else None
        result.append(dict(case_id=case, stratum_id=stratum, phase=phase,
            estimand='skip_minus_enqueue_http_ms', population='all_declared_randomized_workflows',
            unit='workflow', weighting='mean_workflow_within_process_then_equal_process_mean',
            n_design=len(rows), n_censored=sum(r['total_http_ms'] is None for r in rows),
            n_clusters=len(processes), arm_counts={'enqueue':arms[True], 'skip':arms[False]},
            estimate=estimate, status=status, process_estimates=process_rows,
            uncertainty=None, uncertainty_reason='no_predeclared_process_cluster_interval',
            individual_causal_effects=None))
    return result


def _calibration(pairs):
    result = []
    for metric in sorted({r['metric'] for r in pairs}):
        rows = [r for r in pairs if r['metric'] == metric]
        complete = [r for r in rows if r['validity'] == 'complete']
        names=('brier','signed_error_ms','absolute_error_ms','signed_error_count','absolute_error_count')
        workflow_values = defaultdict(lambda:defaultdict(list))
        process_values = defaultdict(lambda:defaultdict(list))
        for r in complete:
            for name in names:
                if r[name] is not None:
                    workflow_values[(r['process_id'],r['workflow_id'])][name].append(r[name])
                    process_values[r['process_id']][name].append(r[name])
        workflow_rows = []
        for (pid,wid),values in workflow_values.items():
            means = {name:fmean(v) for name,v in values.items()}
            workflow_rows.append(dict(process_id=pid,workflow_id=wid,**means))
        fields = {}
        for name in names:
            means = [fmean(v[name]) for v in process_values.values() if v[name]]
            fields[name] = fmean(means) if means else None
        # Fixed deciles, including empty bins. Counts are correlated raw units,
        # never labelled independent experiments or cluster confidence limits.
        bins = []
        if metric in ('necessity', 'service_if_submitted'):
            for i in range(10):
                b = [r for r in complete if min(int(r['forecast']*10),9) == i]
                by_process = defaultdict(list)
                for r in b:
                    by_process[r['process_id']].append(r)
                bins.append(dict(lower=i/10,upper=(i+1)/10,raw_count=len(b),
                    n_clusters=len(by_process),
                    mean_forecast=fmean(fmean(r['forecast'] for r in v) for v in by_process.values()) if b else None,
                    observed_frequency=fmean(fmean(int(r['actual']) for r in v) for v in by_process.values()) if b else None))
        result.append(dict(metric=metric,n_forecast=len(rows),n_label=len(complete),
            n_censored=len(rows)-len(complete),n_clusters=len(process_values),
            raw_unit_counts_are_independent=False, weighting='all_valid_observations_within_process_then_equal_process_mean',
            **fields,workflow_summaries=workflow_rows,
            micro_brier=fmean(r['brier'] for r in complete if r['brier'] is not None)
                if any(r['brier'] is not None for r in complete) else None,
            reliability_bins=bins,uncertainty=None,interval_coverage=None))
    return result


def derive(index, ledgers_by_ref):
    """Pure transformation. Ledgers may be keyed by explicit SHA or path."""
    outcomes, predictions, actions, labels, pairs, captures = [], [], [], [], [], []
    parsed, workflow_ids = {}, set()
    for workflow in index['workflows']:
        if workflow['workflow_id'] in workflow_ids:
            raise ValueError('Duplicate workflow_id')
        workflow_ids.add(workflow['workflow_id'])
        outcomes.append(_outcome(workflow))
        ref = workflow['observer']
        if ref is None:
            captures.append(dict(workflow_id=workflow['workflow_id'],
                status='unsupported' if workflow['status']=='unsupported' else 'capture_invalid',
                reason='no_observer_ledger',support_reason=workflow.get('reason')))
            continue
        key = _ref_key(ref)
        if key not in parsed:
            data = ledgers_by_ref.get(key, ledgers_by_ref.get(ref['path']))
            if data is None:
                captures.append(dict(workflow_id=workflow['workflow_id'], status='capture_invalid',reason='missing_ledger'))
                continue
            parsed[key] = _Ledger(ref, data)
        ledger = parsed[key]
        ledger.validate_pid(workflow)
        if not ledger.capture_valid:
            captures.append(dict(workflow_id=workflow['workflow_id'],status='capture_invalid',reason='observer_integrity'))
            continue  # assigned HTTP outcome remains in ITT
        events = [e for e in ledger.events if ledger.request_matches(e, workflow)]
        # Worker callback request context may be absent. Admit only events
        # joined through exact records/job/instance already bound to this scope.
        dids = {e['decision_id'] for e in events if e['decision_id']}
        instances = {p['decision_begin']['values']['bound']['instance_id']
            for d,p in ledger.decisions.items() if d in dids and p.get('decision_begin')
            and p['decision_begin']['values'].get('bound')}
        rids = {r['record_id'] for e in events for r in e['values'].get('records', [])}
        selected = {e['seq'] for e in events}
        for e in ledger.events:
            if e['seq'] in selected or e['context'].get('request_id') is not None:
                continue
            if any(r['record_id'] in rids or r.get('block_instance') in instances
                   for r in e['values'].get('records', [])):
                events.append(e)
        events.sort(key=lambda e:e['seq'])
        p = _forecast_rows(workflow, ledger, events)
        a = _actions(workflow, ledger, events)
        l = _labels(workflow, ledger, events)
        predictions.extend(p); actions.extend(a); labels.extend(l); pairs.extend(_score_pairs(p,l))
        captures.append(dict(workflow_id=workflow['workflow_id'],status='complete',events=len(events),
            excluded_request_context_events=sum(
                e['context'].get('request_id') in workflow['declared_business_request_ids']
                and not ledger.request_matches(e,workflow) for e in ledger.events),
                             observer_ref=ref,observer_process_pid=ledger.pid))
    return dict(schema=SCHEMA,inventory=index.get('inventory',[]),
        workflow_outcomes=outcomes,predictions=predictions,actual_actions=actions,
        labels=labels,score_pairs=pairs,captures=captures,itt=_itt(outcomes),calibration=_calibration(pairs),
        status_counts=dict(Counter(r['validity'] for r in pairs)),
        limits=dict(cross_independent_block_necessity='not_implemented',
            posterior_bounds_are_cluster_confidence_intervals=False,
            composite_predictions_are_atomic=False, individual_binary_in_beta_band=None,
            missing_counterfactuals_imputed=False, native_cost_scope='observed_miss_only',
            worker_cost_scope='once_per_actual_job', no_individual_causal_gain=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    index = json.loads(args.index.read_text())
    ledgers = {}
    for w in index['workflows']:
        ref=w['observer']
        if ref is None:
            continue
        key=_ref_key(ref)
        if key in ledgers:
            continue
        raw=Path(ref['path']).read_bytes()
        if sha256(raw).hexdigest() != ref['sha256']:
            raise ValueError('Observer SHA mismatch: '+ref['path'])
        ledgers[key]=json.loads(raw)
    result=derive(index,ledgers)
    if args.output.exists():
        raise FileExistsError('Preserve existing result; choose a new output')
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps(dict(output=str(args.output),sha256=sha256(args.output.read_bytes()).hexdigest(),
                         workflows=len(result['workflow_outcomes']))))


if __name__ == '__main__':
    main()
