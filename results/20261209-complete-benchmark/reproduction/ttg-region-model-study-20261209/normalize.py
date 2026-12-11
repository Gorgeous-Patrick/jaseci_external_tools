"""Exact pre-entry production-forecast / complete-native-label joins."""
from collections import defaultdict


def normalize(ledger, request_metadata, source_ref, app, case):
    assert ledger['integrity']['passed'], 'Invalid diagnostic capture cannot be scored'
    estimates=defaultdict(list)
    labels=[]
    last_sequence=0
    for event in ledger['events']:
        assert event['sequence']>last_sequence
        last_sequence=event['sequence']
        rid=event['request_id']
        if rid not in request_metadata:continue
        assert event['role']=='foreground', 'Unexpected background training/prediction'
        if event['kind']=='estimate':
            estimates[(rid,event['model'],event['key'])].append(event)
        elif event['kind']=='native_labels':labels.append(event)
    rows=[]
    for event in labels:
        rid=event['request_id'];meta=request_metadata[rid]
        for native in event['rows']:
            for key,value in native['values'].items():
                earlier=[p for p in estimates[(rid,event['model'],key)]
                         if native['sequence'] is not None and p['sequence']<native['sequence']]
                pred=earlier[0] if earlier else None
                reason=[]
                if pred is None:reason.append('no_actual_forecast_before_native_entry')
                elif pred['revision_start']!=pred['revision_end']:reason.append('ambiguous_feedback_revision')
                elif pred['samples']<pred['min_samples'] or pred['mean'] is None:reason.append('cold_no_learned_forecast')
                valid=not event['result']['censored']
                if not valid:reason.append('incomplete_or_censored_native_scope')
                if native['sequence'] is None:reason.append('missing_native_entry_order')
                else:assert native['sequence']<event['finish_begin']<event['sequence']
                forecast_ok=pred is not None and not any(x in reason for x in ('ambiguous_feedback_revision','cold_no_learned_forecast'))
                target=event['target'] if event['family']=='recursive_call' else 'native_site_executions'
                rows.append(dict(app=app,case=case,track='adaptive_native_prediction',phase=meta['phase'],
                    metric=target,kind='count',unit='count_per_native_source_activation',
                    process_id=str(ledger['pid']),request_id=rid,
                    target_id=f"trace{event['trace']}:row{native['row']}:key{key}",depth=None,
                    prediction=pred['mean'] if forecast_ok else None,
                    actual=value if valid else None,unknown_reason=';'.join(reason) or None,
                    prediction_time=pred['sequence'] if pred else None,
                    outcome_time=event['sequence'] if pred else None,source_ref=source_ref,
                    operation=meta['operation'],origin=native['origin'],model_key=key,
                    samples=pred['samples'] if pred else None,
                    native_entry_sequence=native['sequence'],forecast_event=pred['sequence'] if pred else None))
    return rows
