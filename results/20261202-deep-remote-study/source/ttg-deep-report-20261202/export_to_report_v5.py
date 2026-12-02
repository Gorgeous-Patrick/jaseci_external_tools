"""Plan5 saved metrics + additive stopped/cleanup handoff -> 192-cell export.

No Jac/DB/network/raw-SQL imports or reads. Execute only after explicit stopped
quiet handoff. Plan-v5 and 20 whole Deep10 groups/60 rows ONLY are bound.
"""
import argparse
from collections import Counter
import copy
import csv
import hashlib
import json
from pathlib import Path
import statistics

MODES=('off','conservative','four_removed')
METRIC_FIELDS={
 'HTTP_response_sum_ms':'HTTP_sum_ms','business_requests':'HTTP_requests',
 'data_SQL':'sql_data','control_SQL':'sql_control','other_SQL':'sql_other',
 'total_SQL_SENT':'sql_statements_sent','send_ready_exchanges':'wait_cycles',
 'SQL_completed':'statements_completed','SQL_error':'statements_error','SQL_skipped':'statements_skipped',
 'first_HTTP_ms':'first_HTTP_ms','later_HTTP_sum_ms':'later_HTTP_sum_ms',
 'legacy_single_exchanges':'legacy_single_exchanges','batch_API_exchanges':'batch_API_exchanges',
 'multi_statement_batches':'multi_statement_batches','wire_sendall_calls':'wire_sendall_calls',
 'wire_sync_messages':'wire_sync_messages','wire_ready_messages':'wire_ready_messages',
}
ALL_METRICS=tuple(METRIC_FIELDS)+('DB_sum_ms','DB_union_ms','data_SQL_per_HTTP')


def reference(path):
    p=Path(path).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())


def read(path_or_ref):
    if isinstance(path_or_ref,dict):
        p=Path(path_or_ref['path']);assert reference(p)['sha256']==path_or_ref['sha256'],'Saved artifact changed: '+str(p)
    else:p=Path(path_or_ref)
    return json.loads(p.read_text()),reference(p)


def stats(values):
    if not values:return None
    # Not-applicable (e.g. later HTTP for single-query TPC-H) stays null.
    if all(v is None for v in values):return None
    assert all(type(v)in(int,float)for v in values),'Mixed/missing numeric observations'
    return dict(n=len(values),values=values,median=statistics.median(values),min=min(values),max=max(values),
                mean=statistics.mean(values),stdev=statistics.stdev(values)if len(values)>1 else None)


def metric_values(primary):
    values={key:primary[field]for key,field in METRIC_FIELDS.items()}
    walls=primary['HTTP_ms']
    assert len(walls)==primary['HTTP_requests']
    assert primary['HTTP_sum_ms']==sum(walls) and primary['first_HTTP_ms']==walls[0]
    later=sum(walls[1:])if len(walls)>1 else None
    assert primary['later_HTTP_sum_ms']==later
    assert primary['sql_data']+primary['sql_control']+primary['sql_other']==primary['sql_statements_sent']
    assert primary['statements_completed']+primary['statements_error']+primary['statements_skipped']==primary['sql_statements_sent']
    values['DB_sum_ms']=primary['protocol_sum_ns']/1e6
    values['DB_union_ms']=primary['protocol_union_ns']/1e6
    values['data_SQL_per_HTTP']=primary['sql_data']/primary['HTTP_requests']
    return values


def report_case(case,metadata_cases):
    matches=[r for r in metadata_cases if r['family']==case['family']and r['scale']==case['scale']and
             r['app']==(case['app']if case['family']=='deep'else case['case_id'])]
    assert len(matches)==1,'Case metadata does not match final plan: '+case['key']
    result=copy.deepcopy(matches[0]);result['case_key']=case['key']
    result['expected_HTTP']=case['HTTP_requests'];result['plan_status']=case['status']
    return result


def stage(case_key,kind,entry):
    value=entry.get(kind)
    if value is None:return None,None
    index,index_ref=read(value)
    assert index['case']['key']==case_key and index['stage']==kind
    return index,index_ref


def sample_record(row,index_ref,case,phase):
    assert row['case_key']==case['key'] and row['phase']==phase and row['variant']in MODES
    summary,summary_ref=read(row['summary'])
    assert summary['case']['key']==case['key'] and summary['variant']==row['variant']
    assert summary['phase']==phase and summary['repeat']==row['repeat']
    assert summary['status']==row['status'] and summary['passed']==row['passed']
    result=dict(case_key=case['key'],variant=row['variant'],phase=phase,repeat=row['repeat'],
        native_status=row['status'],passed=row['passed'],index=index_ref,summary=summary_ref,
        plan=summary['plan'],runtime=summary['runtime'],run=summary['run'],
        fixture_metadata=summary['fixture_metadata'],operations=summary.get('operations',[]),
        source_after_scope='Per-case source_after_passed is retained in parent stage metadata',
        error=summary.get('error'),failed_database_preserved=summary.get('failed_database_preserved',False),
        metrics=None,primary=None,request_metrics=None,values=None)
    if row.get('metrics')is not None:
        metrics,metrics_ref=read(row['metrics']);assert metrics['passed']
        result.update(metrics=metrics_ref,primary=metrics['primary'],request_metrics=metrics['request_metrics'],
                      values=metric_values(metrics['primary']),definitions=metrics['definitions'])
        workflow=[r for r in metrics['request_metrics']if r['phase']=='workflow']
        assert len(workflow)==case['HTTP_requests']==metrics['primary']['HTTP_requests']
        assert [r['http_e2e_ms']for r in workflow]==metrics['primary']['HTTP_ms']
    if row['status']=='accepted':assert row['passed']and result['metrics']is not None
    return result


def terminal_status(correctness,primary_index,selected,n):
    if correctness is None:
        return 'not_run' if primary_index is None else 'failed_infrastructure'
    raw=correctness['native_status']
    if raw!='accepted':
        return 'timeout'if raw=='timeout'else('failed_correctness'if raw=='failed_business'else'failed_infrastructure')
    if primary_index is None:return 'not_run'
    failed=[s for s in selected if s['native_status']!='accepted']
    if failed:
        if any(s['native_status']=='timeout'for s in failed):return 'timeout'
        if any(s['native_status']=='failed_business'for s in failed):return 'failed_business'
        return 'failed_infrastructure'
    if primary_index['status']!='complete' or not primary_index.get('source_after_passed'):
        return 'partial_primary'if n else'failed_infrastructure'
    return 'complete'if n==5 else'partial_primary'


def export(plan_path,inventory_path,sweep_path,metadata_path,output,quiet,handoff_path,cleanup_path=None):
    assert quiet,'Explicit stopped quiet handoff required; no live sweep reading'
    plan,plan_ref=read(plan_path);inventory,inventory_ref=read(inventory_path)
    sweep,map_ref=read(sweep_path);metadata,metadata_ref=read(metadata_path)
    handoff,handoff_ref=read(handoff_path)
    assert all(handoff[k]is True for k in ('passed','measurement_complete','execution_finished','all_source_after_passed','all_primary_accepted','all_local_server_exits0'))
    assert handoff['sweep_index_UNMODIFIED']['sha256']==map_ref['sha256']
    assert handoff['plan']['sha256']==plan_ref['sha256']
    assert handoff['primary_rows']==756 and handoff['correctness_identities']==126
    assert handoff['counts']['primary']==dict(excluded_warmup=126,measured=630)
    assert handoff['primary_cells']==126 and handoff['invalid_fixture_cells']==66
    stopped,stopped_ref=read(handoff['stopped_PG'])
    assert stopped['pg_status']==3 and stopped.get('pid')is None and not stopped['pidfile_exists']
    handoff_stages={(s['case'],s['stage']):s for s in handoff['stages']}
    assert len(handoff_stages)==84 and all(s['source_after_passed']for s in handoff_stages.values())
    for item in sweep['stages']:
        expected=handoff_stages[item['case'],item['stage']]['index']
        assert item['index']['path']==expected['path']and item['index']['sha256']==expected['sha256']
    original_handoff=handoff;original_handoff_ref=handoff_ref
    if handoff.get('previous_stopped_handoff')is not None:
        original_handoff,original_handoff_ref=read(handoff['previous_stopped_handoff'])
        assert original_handoff['sweep_index_UNMODIFIED']['sha256']==map_ref['sha256']
    cleanup=None;cleanup_ref=None
    if cleanup_path is None and handoff['cleanup'].get('correction')is not None:
        cleanup_path=handoff['cleanup']['correction']
    if cleanup_path is not None:
        cleanup,cleanup_ref=read(cleanup_path);assert cleanup['passed']
    if sweep['status']=='failed':
        assert original_handoff['cleanup']['benchmark_data_UNAFFECTED']is True
        assert original_handoff['cleanup']['status']=='incomplete_additive_correction_required'
    if cleanup_ref is not None:
        assert handoff['final_stopped_quiet']and handoff['cleanup']['status']=='complete_additive_correction'
        final_stop=handoff['final_cleanup_stopped']
        assert final_stop['pg_status']==3 and final_stop['pid']is None and not final_stop['pidfile_exists']
    cleanup_disposition=dict(original_sweep_status=sweep['status'],original_sweep_error=sweep.get('error'),
        original_cleanup=original_handoff['cleanup'],original_handoff=original_handoff_ref,
        final_cleanup=handoff['cleanup'],followup_receipt=cleanup_ref,
        resolved=cleanup_ref is not None,measurement_complete=True,
        reason='Terminal template-cleanup path containment failure only; original index unchanged. All accepted stage/source proofs bound by durable handoff.')
    assert plan_ref['sha256']=='b88f677ede4f44109701ce47641d1b8cbdc55b27f7ee41556186a67e543a4521'
    assert sweep['status']!='running'and sweep['plan']['sha256']==plan_ref['sha256']
    carry,carry_ref=read(plan['carry_verification'])
    assert carry_ref['sha256']=='230abd647acc6afc79ae079a8e2ea10cbc0cb8b1e6ddff04d45af9dd61b4e3e9'
    assert carry['passed']and carry['timing_carry']is False
    assert len(carry['correctness_carry'])==20 and all(v['samples']==3 for v in carry['correctness_carry'].values())
    assert sum(v['samples']for v in carry['correctness_carry'].values())==60
    assert all(not key.startswith('tpch-')for key in carry['correctness_carry']),'No old TPC-H correctness carry'
    assert carry['all_prior_TPCH_acceptance_excluded']and carry['new_TPCH_template_required']
    assert carry['fresh_TPCH_correctness']==66 and carry['deep_carry']==60
    tpch_checkpoint,tpch_ref=read(carry['new_TPCH_checkpoint'])
    assert tpch_ref['sha256']=='57de1a3d549ff2f8fb92b1c0febb590d4c0975ea31242f04ee9d625c5af2b82a'
    assert carry['correctness_carry']==plan['correctness_carry']
    mapping=dict(cases={})
    # Only sweep-declared index refs and the exact approved carry indexes. No
    # live directory glob and no implicit primary reuse from an older plan.
    for key,binding in plan['correctness_carry'].items():
        mapping['cases'][key]=dict(correctness=binding['index'],correctness_carry=carry_ref)
    declared=set()
    for item in sweep['stages']:
        key=item['case'];kind=item['stage'];assert kind in ('correctness','primary')
        assert (key,kind)not in declared;declared.add((key,kind))
        if item.get('index')is None:continue # explicit stage failure before index exists
        entry=mapping['cases'].setdefault(key,{})
        if kind in entry:
            assert entry[kind]['path']==item['index']['path']and entry[kind]['sha256']==item['index']['sha256']
        entry[kind]=item['index']
    assert plan['kind']=='deep-local-remote-v1'
    cases=plan['cases'];assert len(cases)==64
    assert len(inventory)==192 and len({(r['case_key'],r['variant'])for r in inventory})==192
    assert {r['case_key']for r in inventory}=={c['key']for c in cases}
    for case in cases:assert {r['variant']for r in inventory if r['case_key']==case['key']}==set(MODES)
    by_inventory={(r['case_key'],r['variant']):r for r in inventory}
    cells=[];samples=[];all_correctness=[];reports=[];parent_stages=[]
    for case in cases:
        report=report_case(case,metadata['cases']);reports.append(report)
        entry=mapping.get('cases',{}).get(case['key'],{})
        correct,correct_ref=stage(case['key'],'correctness',entry)
        primary,primary_ref=stage(case['key'],'primary',entry)
        for index,iref,kind in ((correct,correct_ref,'correctness'),(primary,primary_ref,'primary')):
            if index is None:continue
            parent_stages.append(dict(case_key=case['key'],stage=kind,index=iref,status=index['status'],
                passed=index['passed'],source_after_passed=index.get('source_after_passed'),plan=index['plan'],
                declared_carry=entry.get('correctness_carry')if kind=='correctness'else None))
            if index['plan']['sha256']!=plan_ref['sha256']:
                assert kind=='correctness'and entry.get('correctness_carry')is not None,'Undeclared prior correctness lineage'
                # Carry evidence is coordinator-supplied; retain original plan,
                # row/ref identities. Never pool prior measured timings.
                read(entry['correctness_carry'])
        correct_rows={}
        if correct is not None:
            for row in correct['rows']:
                s=sample_record(row,correct_ref,case,'correctness')
                assert s['variant']not in correct_rows;correct_rows[s['variant']]=s;all_correctness.append(s)
        primary_rows=[]
        if primary is not None:
            for row in primary['rows']:
                assert row['phase']in('excluded_warmup','measured')
                s=sample_record(row,primary_ref,case,row['phase']);primary_rows.append(s);samples.append(s)
        for mode in MODES:
            inv=by_inventory[case['key'],mode]
            invalid=inv['status']=='invalid_fixture'or case['status']=='invalid_fixture'
            selected=[s for s in primary_rows if s['variant']==mode]
            measured=[s for s in selected if s['phase']=='measured']
            assert len({s['repeat']for s in measured})==len(measured)
            accepted=[s for s in measured if s['native_status']=='accepted'and s['metrics']is not None]
            n=len(accepted)
            metrics={key:stats([s['values'][key]for s in accepted])for key in ALL_METRICS}
            status='invalid_fixture'if invalid else terminal_status(correct_rows.get(mode),primary,selected,n)
            if status=='not_run'and inv['status']not in('planned','pending'):
                status=inv['status'] # Controller-declared reason, never invented.
            if invalid:
                assert not selected and mode not in correct_rows,'Invalid fixture cannot acquire native/timing samples'
                n=0;metrics={key:None for key in ALL_METRICS}
            cells.append(dict(case_id=report['case_id'],case_key=case['key'],variant=mode,status=status,n=n,
                metrics=metrics,attempted_measured=len(measured),failed_measured=sum(s['native_status']!='accepted'for s in measured),
                failed_warmups=sum(s['native_status']!='accepted'for s in selected if s['phase']=='excluded_warmup'),
                observed_metrics_n=sum(s['metrics']is not None for s in measured),
                excluded_warmups=[dict(repeat=s['repeat'],status=s['native_status'],summary=s['summary'],metrics=s['metrics'])for s in selected if s['phase']=='excluded_warmup'],
                measured_samples=[dict(repeat=s['repeat'],status=s['native_status'],summary=s['summary'],metrics=s['metrics'])for s in measured],
                correctness=correct_rows.get(mode),inventory_status=inv['status'],
                primary_stage_status=None if primary is None else primary['status'],
                indexed_attempt_count_complete=primary is not None and primary['status']=='complete',
                attempt_count_note='Counts are saved indexed attempts; failed stages may have an unindexed failing attempt. Parent sweep/stage errors retained, no invented per-variant attribution.',
                refs=[v for v in (correct_ref,primary_ref)if v is not None]))
    assert len(cells)==192
    invalid=[c for c in cells if c['status']=='invalid_fixture'];assert len(invalid)==66
    result=copy.deepcopy(metadata)
    result.update(accepted=True,frozen=True,quiet=True,cases=reports,cells=cells,samples=samples,
        execution_date=sweep['started_utc'][:10],execution_started_utc=sweep['started_utc'],
        execution_finished_utc=sweep.get('finished_utc'),export_definitions=dict(
            n='Actual accepted measured rows with saved metrics; partial n retained, failed attempts separately retained, never success-only n5.',
            status='Per-variant correctness and primary outcome. failed_business preserves runner status; invalid_fixture is never a query failure.',
            SQL='data + control + other = TOTAL SENT per sample; completed/error/skipped separate. wait_cycles is actual send/Ready exchanges.',
            DB='protocol_sum_ns/union_ns from unique legacy/batch units; no duplicated per-statement batch wall or pure RTT/CPU claim.',
            timing='Saved primary.HTTP_sum_ms/HTTP_ms. First/later from saved fields checked against actual workflow request metrics; one-query later is null.'),
        correctness=all_correctness,parent_stages=parent_stages,stage_map=map_ref,
        measurement_status='complete',cleanup_disposition=cleanup_disposition,
        sweep_status=sweep['status'],sweep_error=sweep.get('error'),sweep_stages=sweep['stages'])
    result['evidence'].update(final_plan=plan_ref,final_inventory=inventory_ref,sweep_index=map_ref,correctness_carry=carry_ref,TPCH_varchar_checkpoint=tpch_ref,stopped_handoff=handoff_ref,stopped_PG=stopped_ref)
    if cleanup_ref is not None:result['evidence']['cleanup_resolution']=cleanup_ref
    excluded=[dict(family='tpch',scope='ALL prior native v1/v3/v4 groups and preflights',
        old_projection_receipt=carry['old_projection_receipt'],replacement_checkpoint=tpch_ref,
        classification='superseded_projection',included_in_cells_or_samples=False,
        reason='Old loader stripped VARCHAR edges; all old successes and Q10 failures preserved but excluded. Old partial Q5 also remains wholly unpooled. Only fresh plan5 TPC-H indexes are used.')]
    result['tpch']['projection_status']='VARCHAR-preserving source checkpoint v3; all22 queries require fresh correctness/template'
    result['tpch']['projection_checkpoint']=tpch_ref
    result['excluded_prior_stages']=excluded
    result['diagnostics']=[] # separate accepted diagnostic inputs may be added later, never synthesized
    for variant in result['variants']:
        variant['runtime']=plan['runtimes'][variant['id']]
        actual=[s['run']for s in samples+all_correctness if s['variant']==variant['id']]
        variant['config']=actual[0]if actual else None
        if actual:assert all(r==actual[0]for r in actual)
    for app in result['apps']:
        for scale,info in app['scales'].items():
            accepted_depth=[]
            for c in all_correctness:
                if c['passed']and c['fixture_metadata'].get('depth')and c['case_key']==app['app']+'-'+scale:
                    proofs=[o['proof']for o in c['operations']if o['passed']]
                    if proofs:
                        accepted_depth.append(dict(variant=c['variant'],operations=len(proofs),
                            proofs=proofs,evidence=c['summary'],scope='Actual correctness, not primary timing'))
            info['native_depth_proofs']=accepted_depth
            if accepted_depth:
                chosen=next((r for r in accepted_depth if r['variant']=='off'),accepted_depth[0])
                info['native_depth']=dict(chosen['proofs'][0],variant=chosen['variant'],evidence=chosen['evidence'],scope=chosen['scope'])
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    assert len(samples)==756 and len(all_correctness)==126
    assert sum(c['n']for c in cells)==630 and sum(c['status']=='complete'for c in cells)==126
    p=output/'report-inputs.json';p.write_text(json.dumps(result,indent=2)+'\n')
    results=dict(passed=True,plan=plan_ref,inventory=inventory_ref,stage_map=map_ref,
        metadata_template=metadata_ref,cells=cells,correctness=all_correctness,samples=samples,
        parent_stages=parent_stages,excluded_prior_stages=excluded,cleanup_disposition=cleanup_disposition,measurement_status='complete',sweep_status=sweep['status'],sweep_error=sweep.get('error'),counts=dict(cells=192,invalid_fixture=66,
            statuses=dict(Counter(c['status']for c in cells)),measured_accepted=sum(c['n']for c in cells),
            measured_attempted=sum(c['attempted_measured']for c in cells),primary_rows=len(samples)))
    q=output/'results.json';q.write_text(json.dumps(results,indent=2)+'\n')
    csv_path=output/'table.csv'
    with csv_path.open('w',newline='')as file:
        fields=['case_id','case_key','variant','status','n','attempted_measured','failed_measured','failed_warmups']+[k+'_'+s for k in ALL_METRICS for s in ('median','min','max','values')]
        writer=csv.DictWriter(file,fieldnames=fields);writer.writeheader()
        for c in cells:
            row={k:c[k]for k in fields if k in c}
            for key in ALL_METRICS:
                for field in ('median','min','max'):row[key+'_'+field]=None if c['metrics'][key]is None else c['metrics'][key][field]
                row[key+'_values']=json.dumps(None if c['metrics'][key]is None else c['metrics'][key]['values'])
            writer.writerow(row)
    manifest=dict(passed=True,producer=reference(__file__),inputs=[plan_ref,inventory_ref,map_ref,metadata_ref,handoff_ref]+([cleanup_ref]if cleanup_ref else[]),
        report=reference(p),results=reference(q),csv=reference(csv_path),counts=results['counts'],
        raw_SQL_read=False,independent_benchmark=False)
    m=output/'manifest.json';m.write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(reference(m)))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True);p.add_argument('--inventory',required=True)
    p.add_argument('--sweep-index',required=True);p.add_argument('--metadata',required=True)
    p.add_argument('--output',required=True);p.add_argument('--quiet',action='store_true')
    p.add_argument('--handoff',required=True);p.add_argument('--cleanup-receipt')
    a=p.parse_args();export(a.plan,a.inventory,a.sweep_index,a.metadata,a.output,a.quiet,a.handoff,a.cleanup_receipt)
