"""Additive count derivation from exact accepted, restored count captures."""
import argparse
import importlib.util
import json
from pathlib import Path
import analyze
import member_proofs
from reanalyze_query_locations import ROOT, ref, checked, write


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def main(args):
    previous=json.loads(args.restores.read_text());assert previous['passed']
    report=ROOT/'reproduction/ttg-complete-report-20261207'
    dep=module('certified_dependencies',report/'join_certified_dependencies.py')
    intra=module('strict_intra_final',report/'infer_intra_dynamic.py')
    sources=[ref(Path(m.__file__)) for m in (analyze,member_proofs,dep,intra)]
    out=args.output;assert not out.exists();out.mkdir(mode=0o700)
    results=[]
    for n,row in enumerate(previous['rows']):
        dest=out/f'case-{n}';dest.mkdir()
        restored=json.loads(checked(row['restore']).read_text());assert restored['passed']
        docs={Path(r['original_ref']['path']).name:json.loads(checked(r['restored_ref']).read_text())
              for r in restored['restored']}
        raw=docs['count-observer-raw-g1.json'];ctl=docs['workflow-controller-receipt.json']
        summary=json.loads(checked(row['summary']).read_text());assert ctl==summary['workflow'] and ctl['complete']
        catalog=json.loads(checked(row['catalog']).read_text())
        wid=ctl['workflow_id'];accesses=[e for e in raw['events'] if e.get('workflow_id')==wid and e['kind']=='native_access']
        snaps=[e['snapshot'] for e in raw['events'] if e.get('workflow_id')==wid and e['kind']=='sql_block_snapshot' and e.get('snapshot_status')=='captured']
        proofs=member_proofs.build_member_proofs(catalog,snaps,accesses,source_ref=catalog['source_ref'],catalog_ref=row['catalog'])
        norm=analyze.normalize_raw_capture(raw,[ctl],member_proofs_by_workflow={wid:proofs['member_proofs']},
            member_map_complete_by_workflow={wid:proofs['member_map_complete']})
        analysis=analyze.analyze_capture(norm);ar=analysis['rows'][0]
        blocks=analyze.normalize_block_snapshots(snaps,proofs['member_proofs'],member_map_complete=proofs['member_map_complete'])
        bound_catalog=dict(document=catalog,catalog_ref=row['catalog'])
        joined=dep.derive(accesses,ar['dynamic_sqlblock_groups'] or [],blocks,proofs['member_proofs'],bound_catalog)
        ir=intra.derive(dict(norm['workflows'][0],complete=True),accesses,joined['groups'],blocks['templates'],proofs['member_proofs'])
        refs=dict(row,proofs=write(dest/'member-proofs.json',proofs),analysis=write(dest/'original-analysis.json',analysis),
            dependency_join=write(dest/'dependency-join.json',joined),intra=write(dest/'strict-intra.json',ir))
        result=dict(case_id=row['case_id'],refs=refs,native_accesses=len(accesses),dynamic_sqlblocks=len(joined['groups']),
            dynamic_uncovered_accesses=len(joined['uncovered_access_ids']),dependency_join_count=len(joined['dependency_joins']),
            dependency_unknowns=len(joined['unknowns']),intra_groups=ir['intra_groups'],intra_uncovered_accesses=ir['intra_uncovered_accesses'],
            intra_unknown_accesses=ir['intra_unknown_accesses'],intra_effective_units=ir['intra_effective_units'],
            member_map_complete=proofs['member_map_complete'],evidence_status=ar['dynamic_sqlblock_status'])
        results.append(result);write(dest/'result.json',result);print(json.dumps(result),flush=True)
    assert sources==[ref(Path(m.__file__)) for m in (analyze,member_proofs,dep,intra)]
    print(json.dumps(write(out/'manifest.json',dict(passed=True,restores=ref(args.restores),source_start_end=sources,
        rows=results,business_executions=0,compiler_executions=0))),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--restores',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);main(p.parse_args())
