"""Small source/metadata-only pending template. NEVER synthesizes measurements."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def ref(p):return dict(path=str(p.resolve()),sha256=hashlib.sha256(p.read_bytes()).hexdigest())


def prepare(output):
    cat=ROOT/'project-notes/measurements/ttg-deep-apps-20261202/checkpoint-v2/catalog.json'
    app_manifest=cat.with_name('manifest.json');source=json.loads(cat.read_text())
    assert ref(app_manifest)['sha256']=='88ee36143915a3566fb1e54e0b020b72890dbfda44fa86159e55c6353a4d56cd'
    apps=[];cases=[]
    for app in source['apps']:
        a=dict(app);a['scales']={}
        for scale in ('moderate','larger'):
            c=next(c for c in source['cases']if c['app']==a['app']and c['scale']==scale)
            a['scales'][scale]=dict(initial_nodes=c['depth']['initial_nodes'],initial_edges=c['depth']['initial_edges'],
                oracle_expected_depth=c['depth']['max_traversed_depth'],oracle_expected_visited=c['depth']['traversed_nodes'],
                oracle_expected_witness=c['depth']['witness_path'],native_depth=None,fixture=c['fixture'])
            cases.append(dict(case_id=a['app']+'/'+scale,family='deep',app=a['app'],scale=scale,title=a['title'],expected_HTTP=3))
        kinds={k.lower():k for k in a['types']}
        chain=next(c for c in source['cases']if c['app']==a['app']and c['scale']=='larger')['depth']['witness_handler_chain']
        a['diagram_chain']=[kinds[k]for k in chain[:4]]
        apps.append(a)
    tpch=ROOT/'jaseci_external_tools/deep_visit_tpch'
    integrity_path=ROOT/'project-notes/measurements/ttg-deep-tpch-20261202/fixture-integrity-v1.json'
    integrity=json.loads(integrity_path.read_text())
    checks={f['scale']:f for f in integrity['fixtures']}
    assert not checks['sf0001']['valid'] and checks['sf001']['valid']
    assert checks['sf0001']['primary_keys']['partsupp']['rows']==800
    assert checks['sf0001']['primary_keys']['partsupp']['unique_keys']==700
    smoke_path=ROOT/'project-notes/measurements/ttg-deep-remote-20261202/smoke-deep-v1/summary.json'
    smoke=json.loads(smoke_path.read_text())
    assert smoke['passed'] and smoke['kind']=='native-Off-smoke-NOT-formal'
    assert len(smoke['operations'])==3 and all(r['passed']for r in smoke['operations'])
    actual=next(a for a in apps if a['app']=='watershed_reaches')['scales']['moderate']
    actual['native_depth']=dict(smoke['operations'][0]['proof'],scope='Off smoke only, three operations; not primary timing',evidence=ref(smoke_path))
    queries=json.loads((tpch/'queries.json').read_text());assert len(queries)==22
    scales=[]
    for scale in ('sf0001','sf001'):
        p=tpch/'fixtures'/scale/'oracles-v1/manifest.json';m=json.loads(p.read_text())
        scales.append(dict(id=scale,label='DBGEN SF '+m['scale_factor'],initial_nodes=sum(m['counts'].values()),
            table_counts=m['counts'],source_manifest=ref(p),native_status=None,
            fixture_status='eligible_for_native_correctness' if checks[scale]['valid']else 'invalid_fixture',
            integrity=ref(integrity_path),
            oracle_scope='Independent SQL; exact integers/NULL/cardinality/order, inherited strict floating tolerances'))
        for query in queries:
            cases.append(dict(case_id=query['case_id']+'/'+scale,family='tpch',app=query['case_id'],scale=scale,
                              title=query['case_id'],expected_HTTP=1,
                              status='planned' if checks[scale]['valid']else 'invalid_fixture'))
    metric_names=('HTTP_response_sum_ms','business_requests','data_SQL','control_SQL','total_SQL_SENT',
                  'send_ready_exchanges','SQL_completed','SQL_error','SQL_skipped','first_HTTP_ms',
                  'later_HTTP_sum_ms','DB_sum_ms','DB_union_ms')
    cells=[dict(case_id=c['case_id'],variant=v,status=c.get('status','pending'),
        n=0 if c.get('status')=='invalid_fixture'else None,metrics={k:None for k in metric_names},
        refs=[ref(integrity_path)]if c.get('status')=='invalid_fixture'else [])
        for c in cases for v in ('off','conservative','four_removed')]
    assert sum(c['status']=='invalid_fixture'for c in cells)==66
    pending=dict(schema='ttg-deep-remote-report-v1',accepted=False,frozen=False,quiet=False,
        execution_date=None,baseline_commit='f4d819c52500ddae4df853d97c948bb0b048a178',
        sample_regime='Proposed excluded warmup + five measured repeats; final accepted plan authoritative',
        topology=dict(jac='LOCAL',postgres='clarity1.eecs.umich.edu',route='Study-owned SSH forwarding; actual accepted route receipts pending',
            restart='Owned PG restart between independent samples; not OS page-cache reset'),
        variants=[dict(id='off',label='TTG Off',runtime=None,config=None),
                  dict(id='conservative',label='Conservative',runtime=None,config=None),
                  dict(id='four_removed',label='Four worker setup statements removed (experimental)',runtime=None,config=None)],
        evidence=dict(app_checkpoint=ref(app_manifest),app_catalog=ref(cat),tpch_queries=ref(tpch/'queries.json'),
            tpch_fixture_integrity=ref(integrity_path),watershed_Off_smoke=ref(smoke_path),
            tpch_initial_source_checkpoint=ref(ROOT/'project-notes/measurements/ttg-deep-tpch-20261202/source-checkpoint-v1.json'),
            study_note=ref(ROOT/'project-notes/ttg-deep-remote-20261202.md')),
        apps=apps,tpch=dict(queries=queries,scales=scales),cases=cases,cells=cells,samples=None,diagnostics=None,
        preparation_only='No measured fields or runtime-native acceptance asserted. Actual accepted export/quiet handoff required; renderer refuses this template.')
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    p=output/'pending-inputs.json';p.write_text(json.dumps(pending,indent=2)+'\n')
    receipt=dict(passed=True,kind='Source metadata preparation ONLY, not render/measurement acceptance',
        pending_input=ref(p),source=ref(Path(__file__)),measured_fields_unset=True,cases=len(cases),variants=3)
    path=output/'manifest.json';path.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(ref(path)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True)
    prepare(parser.parse_args().output)
