"""Additive accepted-report metadata/findings; original numeric export immutable."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def ref(path):
    p=Path(path).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())


def build(output):
    e=ROOT/'project-notes/measurements/ttg-deep-report-20261202'
    source=e/'global-export-v1/report-inputs.json'
    assert ref(source)['sha256']=='341f1485ee1ecd62f9ec53115309a8f61e8c3a0ef245262d69d8aaf26fe24550'
    data=json.loads(source.read_text())
    review_path=ROOT/'project-notes/measurements/ttg-deep-remote-review-20261202/primary756-final-publication-review-v1.json'
    assert ref(review_path)['sha256']=='ce218a729238be0338c41609134a85f47dffb5df5d9715ebbc016b1fb87ee4a7'
    review=json.loads(review_path.read_text());assert review['passed']
    stop_path=ROOT/'project-notes/measurements/ttg-deep-remote-20261202/final-stopped-v2/handoff.json'
    stop=json.loads(stop_path.read_text());assert stop['final_stopped_quiet']
    data['sample_regime']='756 accepted primary workflows: 126 excluded warmups + 630 measured; 126 complete n5 cells. 126 separate correctness identities.'
    data['topology']['route']='Jac LOCAL; owned PostgreSQL on clarity1.eecs.umich.edu via study-owned SSH forwarding. Accepted lifecycle and backend receipts bound; no OS-cache reset.'
    data['completion_evidence']=dict(measurement_finished=True,final_stopped_handoff_created_utc=stop['created_utc'],
        timestamp_scope='Creation time of final stopped receipt, not an inferred timestamp of the last business response',
        original_sweep_finished_utc=data.get('execution_finished_utc'))
    data['accepted_counts']=dict(primary_workflows=756,excluded_warmups=126,measured=630,complete_n5_cells=126,
        correctness_identities=126,invalid_fixture_cells=66,all_primary_business_HTTP=1476,
        all_primary_SQL_SENT=4544577,all_primary_SQL_completed=4544577,all_primary_SQL_error=0,all_primary_SQL_skipped=0,
        all_primary_send_Sync_Ready_cycles=3439290,
        total_scope='ALL756 primary workflows, INCLUDING126 excluded warmups; not n5-only totals')
    cells={(c['case_id'],c['variant']):c for c in data['cells']}
    differences={}
    for family in ('deep','tpch'):
        cases=[c for c in data['cases']if c['family']==family and c['scale']!='sf0001']
        for mode in ('conservative','four_removed'):
            ratios=[cells[c['case_id'],mode]['metrics']['HTTP_response_sum_ms']['median']/cells[c['case_id'],'off']['metrics']['HTTP_response_sum_ms']['median']for c in cases]
            differences[family+':'+mode]=dict(cases=len(ratios),higher=sum(x>1 for x in ratios),lower=sum(x<1 for x in ratios),equal=sum(x==1 for x in ratios))
    data['median_direction_counts']=differences
    data['main_finding']='Conservative HTTP medians are higher than Off in 41/42 runnable cases; four_removed is higher in 42/42. The sole lower Conservative median is NetworkFaults larger (about 0.26%); this is not a statistical-significance claim.'
    flow=e/'FlowAudit-source-explanation-v1/manifest.json'
    assert ref(flow)['sha256']=='670cce98ef164aaba0d6d542cd6b63c261d36eb2d219985503c3d02a480425f1'
    data['evidence'].update(publication_review=ref(review_path),accepted_export=ref(e/'global-export-v1/manifest.json'),
        FlowAudit_source_plan_witness=ref(flow))
    data['flowaudit_finding']=dict(case='watershed_reaches/larger',variant='conservative',repeat=0,
        foreground=dict(ordinary_path=2352,payload=1281),background=dict(ordinary_path=3,payload=3),
        per_HTTP=dict(enqueued=1,native_declines=783,tree_proofs=0),
        scope='One retained actual measured-repeat plan and saved counters; not all-ten exact reasons or CPU attribution',
        actual_program='start:-1 finite Root path only; reach:-1 demands=[]; no resumed regions, tree regions or Visit points',
        blockers=['Whole walker has Root.start + Reach.reach; output-tree certificate requires exactly one entry ability.',
                  'Access prefix rejects self.trace.append. Resumed analysis excludes Visit-only demands.',
                  'Filtered Visit becomes a barrier; Visit fallback requires event.kind==visit.',
                  'Separate linear certificate rejects expression statements and hop predicates.'],
        evidence=ref(flow))
    counter_path=ROOT/'project-notes/measurements/ttg-deep-remote-20261202/deep10-preliminary-v1/representative-counter-witness.json'
    counter=json.loads(counter_path.read_text())
    data['flowaudit_finding']['counter_evidence']=ref(counter_path)
    data['flowaudit_finding']['role_counts']=[]
    for row in counter['rows']:
        if row['case']!='watershed_reaches-larger':continue
        roles=row['roles'];fg=roles['foreground'];bg=roles['background_prefetch']
        data['flowaudit_finding']['role_counts'].append(dict(variant=row['variant'],
            FG_path=fg['purpose_statement_counts'].get('ordinary_path',0),FG_payload=fg['purpose_statement_counts'].get('payload',0),
            FG_export=fg['purpose_statement_counts'].get('snapshot_export',0),
            BG_path=bg['purpose_statement_counts'].get('ordinary_path',0),BG_payload=bg['purpose_statement_counts'].get('payload',0),
            TOTAL_SENT=sum(r['sql_statements_sent']for r in roles.values()),Ready=sum(r['wait_cycles']for r in roles.values())))
    # Select an actual contiguous path fragment for each source diagram. Do not
    # invent a heterogeneous hop by collapsing skipped same-type activations.
    for app in data['apps']:
        witness=app['scales']['larger']['native_depth']['witness_handler_chain']
        kinds={name.lower():name for name in app['types']}
        segment=witness[-4:]if app['app']in('assembly_bom','escalation_org','curriculum_modules','clinical_rounds','energy_distribution','incident_causality')else witness[:4]
        app['diagram_chain']=[kinds[k]for k in segment]
        app['diagram_scope']='Contiguous fragment of accepted native larger-path witness; branching remains in source'
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    # The preparation template referenced a living coordination note. Preserve
    # that historical ref separately and bind a frozen copy for this report.
    old_note=data['evidence'].pop('study_note')
    data['preparation_study_note_reference']=old_note
    frozen_note=output/'context-study-note.md'
    frozen_note.write_bytes(Path(old_note['path']).read_bytes())
    data['evidence']['study_note_snapshot']=ref(frozen_note)
    p=output/'report-inputs.json';p.write_text(json.dumps(data,indent=2)+'\n')
    manifest=dict(passed=True,source=ref(__file__),original_export_input=ref(source),publication=ref(review_path),
        final_input=ref(p),delta='Additive completion wording, accepted counts/findings/source evidence and actual diagram path fragments. Cells/samples/correctness vectors unchanged.',
        numeric_payload_unchanged=True)
    m=output/'manifest.json';m.write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(ref(m)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);build(parser.parse_args().output)
