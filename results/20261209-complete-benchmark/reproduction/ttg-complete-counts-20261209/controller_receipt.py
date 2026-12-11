"""Controller-side receipt attached after HTTP response and app oracle checks."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path


# These are terminal Future outcomes emitted by JobObserver.drain. Cancellation
# establishes quiescence, not successful prefetch, publication, or cache service.
QUIESCENT_JOB_STATUSES = frozenset((
    'finished', 'native_cancelled_result', 'cancelled_before_start',
))


def _jobs_quiescent(jobs):
    return all(type(job) is dict and job.get('status') in QUIESCENT_JOB_STATUSES
               for job in jobs)


def _ref(path):
    path = Path(path).resolve(strict=True)
    return dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def _verify_ref(ref, label):
    if (type(ref) is not dict or not isinstance(ref.get('path'), str)
            or not isinstance(ref.get('sha256'), str)):
        raise ValueError(f'Missing exact {label} path/SHA256 reference')
    actual = _ref(ref['path'])
    if actual['sha256'] != ref['sha256']:
        raise ValueError(f'{label} bytes differ from their bound SHA256')
    return actual


def verify_raw_capture(raw_path, workflow: dict) -> dict:
    """Strictly validate the server export before controller acceptance."""
    ref = _ref(raw_path)
    raw = json.loads(Path(ref['path']).read_text())
    commit_path = Path(ref['path']).with_name(Path(ref['path']).name + '.complete.json')
    commit_ref = _ref(commit_path)
    commit = json.loads(Path(commit_ref['path']).read_text())
    if (commit.get('schema') != 'ttg-complete-counts-raw-export-commit-v1'
            or commit.get('export_passed') is not True
            or commit.get('raw_name') != Path(ref['path']).name
            or commit.get('raw_sha256') != ref['sha256']
            or type(commit.get('server_pid')) is not int):
        raise ValueError('Count observer raw export lacks a matching successful commit receipt')
    if raw.get('schema') != 'ttg-complete-counts-observer-raw-v1':
        raise ValueError('Missing or wrong count observer raw-export schema')
    events = raw.get('events')
    if type(events) is not list or raw.get('event_count') != len(events):
        raise ValueError('Count observer raw export is incomplete')
    if raw.get('dropped') != 0 or raw.get('dropped_by_workflow', {}).get(workflow['workflow_id'], 0) != 0:
        raise ValueError('Count observer dropped events for this workflow')
    expected = Counter(workflow['expected_operation_ids'])
    started = Counter(raw.get('scope_started', {}).get(workflow['workflow_id'], []))
    completed = Counter(raw.get('scope_completed', {}).get(workflow['workflow_id'], []))
    if started != expected or completed != expected:
        raise ValueError('Count observer workflow scopes do not cover the declared operations')
    scoped = [e for e in events if e.get('workflow_id') == workflow['workflow_id']]
    if any(e.get('operation_id') not in expected for e in scoped):
        raise ValueError('Raw count event refers to an undeclared operation')
    if type(workflow.get('process_id')) is not int or workflow['process_id'] <= 0:
        raise ValueError('Workflow process_id must be the positive native server PID')
    if raw.get('server_pid') != workflow['process_id']:
        raise ValueError('Raw count export came from a different native server PID')
    if commit['server_pid'] != workflow['process_id']:
        raise ValueError('Raw export commit came from a different native server PID')
    if any(e.get('pid') != workflow['process_id'] for e in events):
        raise ValueError('Raw count event PID differs from the native server PID')
    return dict(**ref, export_commit_ref=commit_ref,
                schema=raw['schema'], event_count=len(events),
                dropped=raw['dropped'], scoped_event_count=len(scoped),
                operations_started=sum(started.values()),
                operations_completed=sum(completed.values()))


def make_receipt(workflow: dict, operation_receipts: list[dict], *,
                 correctness_by_operation: dict[str, bool], raw_capture_ref: dict,
                 catalog_ref: dict, member_proofs_ref: dict | None,
                 member_map_complete: bool) -> dict:
    """Build the separate client/oracle half; contains no timing values.

    operation_receipts are controller records after the existing post-response
    drain. The caller runs the original adapter comparator before marking an
    operation observed. This function does not reinterpret outputs or infer
    correctness.
    """
    expected = list(workflow['expected_operation_ids'])
    verified_raw = verify_raw_capture(raw_capture_ref['path'], workflow)
    if verified_raw['sha256'] != raw_capture_ref.get('sha256'):
        raise ValueError('Raw count export reference does not match verified bytes')
    source_refs = workflow.get('business_source_refs')
    if type(source_refs) is not list or not source_refs:
        raise ValueError('Workflow lacks exact business source file references')
    verified_sources = [_verify_ref(ref, 'business source') for ref in source_refs]
    source_reuse_ref = _verify_ref(workflow.get('source_reuse_receipt_ref'),
                                  'source-reuse acceptance receipt')
    verified_catalog = _verify_ref(catalog_ref, 'compiled catalog')
    if workflow['policy_mode'] == 'base':
        # The Base native snapshot is still valid count evidence when a
        # source/member join is ambiguous. Preserve that limitation explicitly;
        # the offline analyzer reports inter grouping as unknown in that case.
        verified_member_proofs = (None if member_proofs_ref is None
                                  else _verify_ref(member_proofs_ref, 'Base member proofs'))
    else:
        verified_member_proofs = (None if member_proofs_ref is None
                                  else _verify_ref(member_proofs_ref, 'member proofs'))
    observed = []
    details = []
    for operation_id in expected:
        rows = [r for r in operation_receipts if r.get('operation_id') == operation_id]
        if len(rows) != 1:
            details.append(dict(operation_id=operation_id, status='missing_or_duplicate_receipt'))
            continue
        row = rows[0]
        complete = (row.get('response_completed') is True
                    and row.get('http_status') is not None
                    and 200 <= row['http_status'] < 300
                    and row.get('parse_status') == 'passed'
                    and row.get('drain_status') == 'passed')
        drain = row.get('post_response_drain')
        if type(drain) is not dict:
            complete = False
            drain = {}
        pool_jobs = drain.get('pool_jobs')
        if type(pool_jobs) is not list:
            complete = False
            pool_jobs = []
        pool_futures = drain.get('observed_pool_futures')
        if (drain.get('pending') != 0 or type(pool_futures) is not int
                or pool_futures != len(pool_jobs)):
            complete = False
        if workflow['policy_mode'] == 'off':
            if pool_futures != 0 or pool_jobs:
                complete = False
        elif not _jobs_quiescent(pool_jobs):
            complete = False
        correct = correctness_by_operation.get(operation_id) is True
        if complete and correct:
            observed.append(operation_id)
        details.append(dict(
            operation_id=operation_id,
            http_request_id=row.get('http_request_id'),
            response_completed=row.get('response_completed') is True,
            http_status=row.get('http_status'),
            parse_status=row.get('parse_status'),
            drain_status=row.get('drain_status'),
            drain_pending=drain.get('pending'),
            observed_pool_futures=pool_futures,
            pool_jobs=pool_jobs,
            correctness_passed=correct,
            receipt_ref=row.get('receipt_ref'),
            dispatch_identity_ref=row.get('dispatch_identity_ref'),
        ))
    counts = Counter(r.get('operation_id') for r in operation_receipts)
    receipt_passed = (all(counts[x] == 1 for x in expected)
                      and not (set(counts) - set(expected))
                      and all(d.get('response_completed') and d.get('http_status') is not None
                              and 200 <= d['http_status'] < 300
                              and d.get('parse_status') == 'passed'
                              and d.get('drain_status') == 'passed'
                              and d.get('drain_pending') == 0
                              and type(d.get('observed_pool_futures')) is int
                              and d.get('observed_pool_futures') == len(d.get('pool_jobs', []))
                              and (d.get('observed_pool_futures') == 0 if workflow['policy_mode'] == 'off'
                                   else _jobs_quiescent(d.get('pool_jobs', [])))
                              for d in details))
    correctness_passed = (set(correctness_by_operation) == set(expected)
                          and all(correctness_by_operation[x] is True for x in expected))
    return dict(
        **{k: workflow[k] for k in ('case_id', 'app', 'scale', 'repeat_id', 'process_id',
                                    'workflow_id', 'policy_mode', 'fixture_sha256',
                                    'input_fingerprint', 'business_source_roots')},
        expected_operation_ids=expected,
        observed_operation_ids=observed,
        complete=(receipt_passed and correctness_passed and observed == expected),
        receipt_passed=receipt_passed,
        correctness_passed=correctness_passed,
        operation_receipts=details,
        raw_capture_ref={k: verified_raw[k] for k in ('path', 'sha256')},
        raw_export_commit_ref=verified_raw['export_commit_ref'],
        raw_capture_verification={k: verified_raw[k] for k in (
            'schema', 'event_count', 'dropped', 'scoped_event_count',
            'operations_started', 'operations_completed')},
        catalog_ref=verified_catalog,
        member_proofs_ref=verified_member_proofs,
        member_map_complete=bool(member_map_complete),
        business_source_refs=verified_sources,
        source_reuse_receipt_ref=source_reuse_ref,
        provenance_refs=[dict(kind='business_source', **ref) for ref in verified_sources]
                        + [dict(kind='source_reuse_acceptance', **source_reuse_ref),
                           dict(kind='compiled_catalog', **verified_catalog),
                           dict(kind='count_observer_raw', **{k: verified_raw[k]
                                                             for k in ('path', 'sha256')}),
                           dict(kind='count_observer_raw_commit', **verified_raw['export_commit_ref'])]
                        + ([dict(kind='member_proofs', **verified_member_proofs)]
                           if verified_member_proofs is not None else []),
        timing_comparison='not_measured',
    )
