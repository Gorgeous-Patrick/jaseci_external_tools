"""Partial317 saved-evidence analysis; frozen4935, one native process at a time.

No runtime/model imports, SQL, experiment, archive implementation, or changes to
original evidence. Transport/redundant-input release belong to T3's bound APIs.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import resource
import sys
import traceback


REPO = Path('/home/baichuan/jaseci')
ROOT = Path('/dev/shm/ttg-cost-model-accuracy-20261203-bed03b8a-formal-analysis-partial-v1')
META = Path('/dev/shm/ttg-cost-model-accuracy-20261203-bed03b8a-formal-v3/partial-report-t3-v1')
INDEX_SHA = '277a7546d5cd5f7e268d5eb80a9af72ff0920733cb37e60137c9ea6f6c00dc15'
BUDGET_SHA = '962f1ede788f4e352d483467b0e6c5141b10252aa98cb7f801d237694e948b57'
BINDING_SHA = '49cf5c9f7a2a391aea1f2fd5d3ad459b76adc4460f5e533f9fdcbe0731fac13f'
ADAPTER = REPO/'reproduction/ttg-cost-model-accuracy-20261203/bounded_process_analysis.py'
ADAPTER_SHA = '1acfbc56eceea5ebf019f2e6a6c4b718ee7894817c2a7475094441534cd3fdbe'
BYTE_CAP = 8 * 1024**3


def reference(path):
    p = Path(path)
    h = sha256()
    with p.open('rb') as stream:
        for b in iter(lambda: stream.read(1024**2), b''):
            h.update(b)
    return dict(path=str(p.resolve()), sha256=h.hexdigest())


def checked(ref):
    if reference(ref['path'])['sha256'] != ref['sha256']:
        raise ValueError('Source/evidence SHA mismatch: '+ref['path'])
    return Path(ref['path'])


def read(ref):
    with checked(ref).open() as stream:
        return json.load(stream)


def load(ref, name):
    spec = importlib.util.spec_from_file_location(name, checked(ref))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def save(path, value):
    # Stream JSON, including potentially large per-process output, never stringify
    # a second complete copy. Existing artifacts are immutable.
    with path.open('x') as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        stream.write('\n')
    return reference(path)


def scratch_bytes():
    return sum(p.stat().st_size for p in ROOT.rglob('*') if p.is_file())


def normalized(row):
    """Exact saved receipts -> frozen analyzer schema; no label construction."""
    d = read(row['summary_ref'])
    pid = row['native_process_pid']
    assert type(pid) is int and pid > 0 and pid == d['business_process_pid']
    cell = d['cell']
    assert d['passed'] and d['status'] == 'accepted_formal' and d['formal_sample']
    assert d['state_verified'] and d['actual_mode_proof']['passed']
    assert cell['cell_id'] == row['cell_id'] and cell['case_id'] == row['case_id']
    assert cell['track'] == row['track'] and cell['capture'] and row['capture_accuracy']
    assert row['track'] in ('observational', 'randomized')
    pre = read(d['pre_HTTP_provenance'])
    definitions = {w['workflow_id']: w for w in cell['workflows']}
    ws = []
    for w in d['workflows']:
        assert w['outcome_status'] == 'accepted_formal' and w['business_oracle_passed']
        assert w['process_id'] == pid and w['pre_HTTP_provenance'] == d['pre_HTTP_provenance']
        ids = w['declared_business_request_ids']
        assert ids == pre['workflows'][w['workflow_id']]
        assert ids == [r['request_id'] for r in w['business_requests']]
        requests = []
        for r in w['business_requests']:
            assert r['process_id'] == pid and r['response_completed']
            assert r['business_oracle_passed'] and r['drain_status'] == 'passed' and not r.get('censored')
            requests.append(dict(request_id=r['request_id'], server_generation=r['generation'],
                observer_process_pid=pid, http_ms=r['total_http_ms'], status='complete'))
        assignment = w['assignment']
        if assignment is not None:
            assert row['track'] == 'randomized'
            assert all(pre['assignments'][rid] == assignment for rid in ids)
            assignment = dict(assignment, generated_before_http=True,
                              provenance_ref=d['pre_HTTP_provenance'])
        else:
            assert row['track'] == 'observational'
        observer, = w['observer_refs']
        ws.append(dict(workflow_id=w['workflow_id'], phase=w['phase'], status='complete',
            stratum_id=w['stratum_id'], assignment=assignment,
            declared_business_request_ids=ids, business_requests=requests,
            observer=observer, observer_process_pid=pid, total_http_ms=w['total_http_ms'],
            input_stratum=definitions[w['workflow_id']].get('decay_input'),
            evidence_refs=[row['summary_ref'], d['pre_HTTP_provenance']]))
    assert Counter(w['phase'] for w in ws) == row['phase_workflow_counts']
    assert d['chunk_manifest'] == row['chunk_manifest_ref']
    return dict(process_id=pid, observer_process_pid=pid, cell_id=row['cell_id'],
        case_id=row['case_id'], track=row['track'], stage='formal', capture_accuracy=True,
        replicate_id=row['replicate_id'], chunk_manifest=row['chunk_manifest_ref'], workflows=ws)


def run():
    index = read(dict(path=str(META/'canonical-index.json'), sha256=INDEX_SHA))
    budget = read(dict(path=str(META/'restore-budget.json'), sha256=BUDGET_SHA))
    binding = read(dict(path=str(ROOT/'source-binding-v2.json'), sha256=BINDING_SHA))
    assert binding['passed'] and Path(binding['scratch_root']) == ROOT
    assert index['accepted_cells'] == 317
    rows = [r for r in index['accepted_processes'] if r['capture_accuracy']]
    assert len(rows) == 127 and Counter(r['track'] for r in rows) == {'observational':63, 'randomized':64}
    assert len({r['native_process_pid'] for r in rows}) == 127
    for dependency in binding['dependencies']:
        checked(dependency)
    sys.path.insert(0, str(REPO/'reproduction/ttg-cost-model-accuracy-20261203/execution'))
    transport = load(binding['restore_source'], '_partial_reviewed_transport')
    release = load(binding['release_source'], '_partial_reviewed_release')
    adapter = load(dict(path=str(ADAPTER), sha256=ADAPTER_SHA), '_partial_frozen4935')
    resource.setrlimit(resource.RLIMIT_AS, (BYTE_CAP, BYTE_CAP))
    out = ROOT/'derived-accuracy-v1'
    out.mkdir(exist_ok=False)
    cases = defaultdict(list)
    for row in rows:
        cases[row['case_id']].append(row)
    log = (out/'progress.jsonl').open('x', buffering=1)
    completed, case_refs = [], []

    def event(kind, **values):
        log.write(json.dumps(dict(kind=kind, utc=datetime.now(timezone.utc).isoformat(), **values))+'\n')
        print(json.dumps(dict(kind=kind, **values)), flush=True)

    event('start', processes=127, cases=len(cases), scratch_root=str(ROOT),
          source=reference(__file__), adapter_sha256=ADAPTER_SHA,
          file_stop_cap=BYTE_CAP, address_space_cap=BYTE_CAP)
    for case, case_rows in cases.items():
        folder = out/sha256(case.encode()).hexdigest()[:20]
        folder.mkdir()
        normalized_processes = [normalized(row) for row in case_rows]
        by_pid = {r['native_process_pid']:r for r in case_rows}
        restored = {}

        def resolve(ref, *, process_id):
            assert type(process_id) is int
            if process_id not in restored:
                row = by_pid[process_id]
                manifest = read(row['chunk_manifest_ref'])
                assert manifest['process_identity']['observer_process_pid'] == process_id
                refs = [row['chunk_manifest_ref']] + [c['ledger'] for c in manifest['chunks']]
                refs = list({(r['path'],r['sha256']):r for r in refs}.values())
                if scratch_bytes()+budget['restore_arguments']['max_total_staging_bytes'] > BYTE_CAP:
                    raise ValueError('NEW analysis file stop cap before next restore')
                stage = ROOT/'inputs'/('process-'+str(process_id))
                event('restore_begin', case_id=case, cell_id=row['cell_id'], process_id=process_id,
                      ledger_count=len(manifest['chunks']))
                result = transport.restore_refs(row['restore_allowlist_ref'], refs, stage,
                    scratch_root=ROOT, **budget['restore_arguments'])
                assert result['passed']
                restored[process_id] = dict(stage=stage,
                    aliases={(r['original_ref']['path'],r['original_ref']['sha256']):r['restored_ref']
                             for r in result['restored']})
                del manifest, result
            item = restored[process_id]['aliases'][(ref['path'],ref['sha256'])]
            return dict(local_path=item['path'], sha256=item['sha256'])

        sink = adapter.DirectorySink(folder/'processes')

        def persist(pid, payload):
            receipt = sink(pid, payload)
            checked(receipt['artifact'])
            if scratch_bytes() > BYTE_CAP:
                raise ValueError('NEW analysis file stop cap after persistence; copies retained')
            return receipt

        def released(pid, access, persisted):
            state = restored[pid]
            receipt = release.release_restored_process(pid, access, persisted,
                restore_receipt_ref=reference(state['stage']/'restore-receipt.json'))
            completed.append(dict(process_id=pid, cell_id=by_pid[pid]['cell_id'], case_id=case,
                track=by_pid[pid]['track'], artifact=persisted['artifact'], release_receipt=receipt,
                source_after=by_pid[pid]['producer_source_after']))
            del restored[pid]
            event('process_complete', process_id=pid, case_id=case, completed=len(completed),
                  artifact=persisted['artifact'], peak_RSS_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024)

        try:
            result = adapter.analyze_bounded(dict(processes=normalized_processes, stage='formal',
                analysis_scope='Accepted partial317 only; per-case, original process clusters'),
                resolve, persist, release_process=released,
                max_document_bytes=budget['restore_arguments']['max_materialized_bytes'])
            result.update(case_id=case, partial=True, actual_processes=len(case_rows),
                planned_processes=6, whole_policy_accuracy='not_measured')
            case_refs.append(save(folder/'case-analysis.json', result))
            event('case_complete', case_id=case, cases_completed=len(case_refs))
        except BaseException as exc:
            save(out/'failure.json', dict(passed=False, case_id=case, completed=completed,
                error=type(exc).__name__, message=str(exc), traceback=traceback.format_exc(),
                failed_input_copies_retained=True))
            raise
    assert len(completed) == 127
    manifest_ref = save(out/'manifest.json', dict(passed=True, partial=True,
        accepted_formal_cells=317, planned_formal_cells=705, accuracy_processes=127,
        common_only_processes_not_restored=190, case_analyses=case_refs,
        processes=completed, canonical_index=dict(path=str(META/'canonical-index.json'),sha256=INDEX_SHA),
        budget=dict(path=str(META/'restore-budget.json'),sha256=BUDGET_SHA),
        binding=dict(path=str(ROOT/'source-binding-v2.json'),sha256=BINDING_SHA),
        source=reference(__file__), native_experiments=0, original_archives_untouched=True,
        max_RSS_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024))
    event('complete', manifest=manifest_ref, processes=127)
    log.close()


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--run', action='store_true', required=True)
    parser.parse_args()
    run()
