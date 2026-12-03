"""Pure chunk-manifest normalization around frozen accuracy analyzer v2.

No discovery files are opened here. Inputs are explicit stopped-process outcome
receipts, chunk manifests and closed observer documents supplied by the reader.
One original workflow/local-ID ledger is derived at a time. Aggregation then uses
the ORIGINAL process cluster, never the chunk number or restarted observer IDs.
"""
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from pathlib import Path


FROZEN_ANALYZER=Path('/home/baichuan/jaseci/project-notes/measurements/ttg-cost-model-accuracy-20261203/derivatives-checkpoint-v2/accuracy_derivatives.py')


def _analyzer():
    # Source-only helper import, not a runtime/model/compiler import. The actual
    # reader must bind this file to checkpoint080ee and verify source bytes.
    if sha256(FROZEN_ANALYZER.read_bytes()).hexdigest()!='64a387bf0cb98d224d2fa6e63eb5f81d78a5c38c67b2dc98f8e062ba61f97f24':
        raise ValueError('Frozen analyzer080ee source hash changed')
    spec=importlib.util.spec_from_file_location('_accuracy_chunk_frozen_derivative',FROZEN_ANALYZER)
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value)
    return value


def _same_ref(a,b):
    return (a.get('path'),a.get('sha256'))==(b.get('path'),b.get('sha256'))


def _lookup(table,ref):
    if not isinstance(ref,dict) or not ref.get('path') or not ref.get('sha256'):
        raise ValueError('Exact path/SHA reference required')
    return table.get(ref['sha256'],table.get(ref['path']))


def _workflow_key(process_id,workflow_id):
    # Length-prefixed components avoid delimiter collisions. Local IDs remain
    # explicitly available for original manifest/event joins.
    p=json.dumps([type(process_id).__name__,process_id],separators=(',',':'))
    return str(len(p))+':'+p+str(len(workflow_id))+':'+workflow_id


def derive_chunked(index,manifests_by_ref,ledgers_by_ref,*,analyzer=None):
    """Return normalized tables; no I/O, RNG, model reads or invented labels.

    index.processes: [{process_id, case_id, track, chunk_manifest:{path,sha256},
      workflows:[{workflow_id,phase,status,declared_business_request_ids,
        business_requests,assignment?,total_http_ms?,evidence_refs?...}]}].
    Index outcomes are CONTROLLER receipts/oracles, not chunk dispatch status.
    Caller namespaces independent model/fixture processes before calling.
    """
    A=analyzer or _analyzer()
    outputs={name:[] for name in ('workflow_outcomes','predictions','actual_actions','labels',
                                 'score_pairs','captures')}
    processes=[];manifest_rows=[];unsupported=[];seen_processes=set();seen_ledgers=set()
    for process in index['processes']:
        pid=process['process_id']
        if type(pid) not in (str,int):raise ValueError('Explicit primitive process cluster ID required')
        if pid in seen_processes:raise ValueError('Duplicate process cluster')
        seen_processes.add(pid)
        workflows=process['workflows']
        if len({w['workflow_id'] for w in workflows})!=len(workflows):
            raise ValueError('Duplicate workflow within process')
        ref=process.get('chunk_manifest')
        manifest=_lookup(manifests_by_ref,ref) if ref is not None else None
        if ref is not None and manifest is None:
            raise ValueError('Declared chunk manifest is missing')
        if manifest is None:
            # Explicit unlaunched/unsupported rows: no invented request IDs,
            # capture, randomization, PID, HTTP outcome or zero-valued latency.
            for w in workflows:
                if w.get('business_requests') or w.get('total_http_ms') is not None:
                    raise ValueError('Actual outcomes without a declared chunk manifest')
                unsupported.append(dict(process_id=pid,case_id=process['case_id'],track=process['track'],
                    stage=w.get('stage',process.get('stage',index.get('stage'))),
                    workflow_id=_workflow_key(pid,w['workflow_id']),workflow_local_id=w['workflow_id'],
                    phase=w['phase'],status=w['status'],stratum_id=w.get('stratum_id'),assignment=w.get('assignment'),
                    declared_business_request_ids=w.get('declared_business_request_ids',[]),
                    declared_operations=w.get('declared_operations'),completed_operations=0,
                    outcome_complete=False,total_http_ms=None,reason=w.get('reason'),
                    evidence_refs=w.get('evidence_refs',[])))
            continue
        if manifest.get('schema')!='ttg-accuracy-chunks-v1':raise ValueError('Wrong chunk manifest schema')
        identity=manifest['process_identity']
        for name in ('observer_process_pid','model_object_id','block_count_store_object_id'):
            if identity.get(name) is None:raise ValueError('Missing actual process/model identity')
        if process.get('observer_process_pid',identity['observer_process_pid'])!=identity['observer_process_pid']:
            raise ValueError('Process observer PID mismatch')
        if manifest['workflows_planned']!=len(workflows):raise ValueError('Planned workflow inventory mismatch')
        chunks={};indices=set()
        for row in manifest['chunks']:
            wid=row['workflow_id'];i=row['workflow_index']
            if wid in chunks or i in indices:raise ValueError('Duplicate chunk/workflow')
            if i>=len(workflows) or workflows[i]['workflow_id']!=wid:
                raise ValueError('Chunk does not match declared workflow order')
            if row['process_identity']!=identity:raise ValueError('Model/count-store identity changed between chunks')
            if row['assignment_sha256']!=manifest['assignment_sha256']:
                raise ValueError('Assignment map changed between chunks')
            if row.get('ledger_local_revisions') is not True:raise ValueError('Missing ledger-local revision scope')
            if not _same_ref(row['ledger'],row['capture_integrity']['ledger']):
                raise ValueError('Chunk/flush ledger reference mismatch')
            if (row['ledger']['sha256'] in seen_ledgers):
                raise ValueError('A ledger cannot stand for two workflow chunks')
            seen_ledgers.add(row['ledger']['sha256']);indices.add(i);chunks[wid]=row
        if manifest['workflows_closed']!=len(chunks):raise ValueError('Closed chunk count mismatch')
        process_capture_valid=(manifest.get('finished') is True and not manifest.get('failed')
                               and manifest.get('active_requests')==0)
        processes.append(dict(process_id=pid,case_id=process['case_id'],track=process['track'],
            stage=process.get('stage',index.get('stage')),
            model_history_identity=identity,chunk_manifest_ref=ref,
            workflows_planned=len(workflows),closed_ledgers=len(chunks),
            capture_status='complete' if process_capture_valid else 'manager_failed_or_unfinished',
            failures=manifest.get('failures',[])))
        for w in workflows:
            wid=w['workflow_id'];row=chunks.get(wid)
            if row is not None:
                if row['declared_request_ids']!=w['declared_business_request_ids']:
                    raise ValueError('Chunk/controller request identity/order mismatch')
                if any(rid not in row['declared_request_ids'] for rid in row['drained_request_ids']):
                    raise ValueError('Undeclared drained request')
                if w.get('observer') is not None and not _same_ref(w['observer'],row['ledger']):
                    raise ValueError('Controller/chunk ledger mismatch')
            receipt=dict(w,process_id=pid,case_id=process['case_id'],
                observer_process_pid=identity['observer_process_pid'],
                observer=row['ledger'] if row else None)
            if w.get('process_id',pid)!=pid:raise ValueError('Workflow changed process cluster')
            if w.get('case_id',process['case_id'])!=process['case_id']:raise ValueError('Workflow changed case')
            if row is not None:
                ledger=_lookup(ledgers_by_ref,row['ledger'])
                if ledger is None:raise ValueError('Declared closed observer ledger is missing')
                if ledger.get('observer_process_pid')!=identity['observer_process_pid']:
                    raise ValueError('Chunk ledger PID mismatch')
                valid=(process_capture_valid and row['capture_integrity'].get('passed') is True)
                # No mutation of captured input to force invalid integrity. The
                # frozen analyzer keeps the assigned HTTP outcome but receives
                # no accepted diagnostic document for an invalid manager.
                supplied={row['ledger']['sha256']:ledger} if valid else {}
            else:supplied={}
            derived=A.derive(dict(schema='ttg-accuracy-normalized-workflow-v1',workflows=[receipt]),supplied)
            global_wid=_workflow_key(pid,wid)
            for name in outputs:
                for item in derived[name]:
                    item.update(workflow_local_id=wid,workflow_id=global_wid,track=process['track'],
                        phase=w['phase'],stage=w.get('stage',process.get('stage',index.get('stage'))),
                        process_id=pid,chunk_manifest_ref=ref,
                        chunk_workflow_index=row['workflow_index'] if row else None,
                        model_history_identity=identity)
                    if row is not None:
                        sha=row['ledger']['sha256']
                        item['chunk_ledger_ref']=row['ledger']
                        item['decision_ref']=dict(ledger_sha256=sha,local_id=item.get('decision_id'))
                        item['revision_scope']=dict(ledger_sha256=sha,
                            engine_local_id=item.get('engine_id'),absolute_model_revision=None)
                        if item.get('epoch') is not None:
                            item['epoch_ref']=dict(ledger_sha256=sha,local_id=item['epoch'])
                    outputs[name].append(item)
            manifest_rows.append(dict(process_id=pid,workflow_id=global_wid,workflow_local_id=wid,
                chunk_manifest_ref=ref,chunk_receipt=row,
                dispatch_drains_complete=row.get('workflow_outcome_complete') if row else None,
                controller_outcome_complete=derived['workflow_outcomes'][0]['outcome_complete'],
                capture_status='accepted_closed' if row and valid else 'capture_invalid_or_absent',
                completion_authority='HTTP/controller/oracle receipt; never dispatch chunk completion alone'))
    outputs['workflow_outcomes'].extend(unsupported)
    calibration=[]
    for track,stage,phase in sorted({(r['track'],r['stage'],r['phase']) for r in outputs['score_pairs']},key=repr):
        rows=[r for r in outputs['score_pairs'] if (r['track'],r['stage'],r['phase'])==(track,stage,phase)]
        calibration.append(dict(track=track,stage=stage,phase=phase,metrics=A._calibration(rows)))
    itt=[]
    for track,stage in sorted({(r['track'],r['stage']) for r in outputs['workflow_outcomes']},key=repr):
        rows=[r for r in outputs['workflow_outcomes'] if (r['track'],r['stage'])==(track,stage)]
        itt.extend(dict(row,track=track,stage=stage) for row in A._itt(rows))
    return dict(schema='ttg-accuracy-chunked-normalization-v1',analysis_scope=index.get('analysis_scope'),
        inventory=index.get('inventory',[]),processes=processes,workflow_chunk_receipts=manifest_rows,
        **outputs,calibration=calibration,itt=itt,
        counts=dict(planned_processes=len(seen_processes),process_clusters=len(processes),workflows=len(outputs['workflow_outcomes']),
            closed_ledgers=len(seen_ledgers),capture_statuses=dict(Counter(r['status'] for r in outputs['captures']))),
        invariants=dict(process_cluster_is_not_chunk=True,model_history_preserved_by_manager_identity=True,
            all_observer_ids_revisions_SHA_local=True,absolute_revision_reconstructed=False,
            known_required_need_not_scored=True,dispatch_completion_not_business_oracle=True,
            frozen_analyzer_unchanged=True))
