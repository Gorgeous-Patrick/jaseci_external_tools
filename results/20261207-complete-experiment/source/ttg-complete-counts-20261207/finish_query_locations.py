"""Consume verified additive catalogs/restores with exact query-location proofs."""
import argparse
import importlib.util
import json
from pathlib import Path
import analyze
import member_proofs_query_locations_v2 as mapper
from reanalyze_query_locations import ref, checked, write, ROOT


def main(args):
    previous=json.loads(args.manifest.read_text()); assert previous['passed']
    out=args.output; assert not out.exists(); out.mkdir(mode=0o700)
    ip=ROOT/'reproduction/ttg-complete-report-20261207/infer_intra_dynamic.py'
    spec=importlib.util.spec_from_file_location('strict_intra',ip)
    intra=importlib.util.module_from_spec(spec);spec.loader.exec_module(intra)
    sources=[ref(p) for p in (Path(__file__),Path(mapper.__file__),Path(analyze.__file__),ip)]
    results=[]
    for n,previous_row in enumerate(previous['rows']):
        case=previous_row['case_id']; target=out/f'case-{n:02d}'; target.mkdir()
        catalog=json.loads(checked(previous_row['refs']['catalog']).read_text())
        restored=json.loads(checked(previous_row['refs']['restore']).read_text());assert restored['passed']
        docs={Path(r['original_ref']['path']).name:json.loads(checked(r['restored_ref']).read_text())
              for r in restored['restored']}
        raw=docs['count-observer-raw-g1.json'];ctl=docs['workflow-controller-receipt.json']
        summary=json.loads(checked(previous_row['original_summary']).read_text())
        assert ctl==summary['workflow'] and ctl['complete'];wid=ctl['workflow_id']
        accesses=[e for e in raw['events'] if e.get('workflow_id')==wid and e['kind']=='native_access']
        snaps=[e['snapshot'] for e in raw['events'] if e.get('workflow_id')==wid and
               e['kind']=='sql_block_snapshot' and e.get('snapshot_status')=='captured']
        proofs=mapper.build_member_proofs(catalog,snaps,accesses,
            source_ref=catalog['source_ref'],catalog_ref=previous_row['refs']['catalog'])
        norm=analyze.normalize_raw_capture(raw,[ctl],member_proofs_by_workflow={wid:proofs['member_proofs']},
             member_map_complete_by_workflow={wid:proofs['member_map_complete']})
        analysis=analyze.analyze_capture(norm); ar=analysis['rows'][0]
        blocks=analyze.normalize_block_snapshots(snaps,proofs['member_proofs'],
            member_map_complete=proofs['member_map_complete'])
        ir=intra.derive(dict(norm['workflows'][0],complete=ctl['complete']),accesses,
             ar['dynamic_sqlblock_groups'] or [],blocks['templates'],proofs['member_proofs'])
        refs=dict(previous_row['refs'],proofs=write(target/'member-proofs.json',proofs),
                  analysis=write(target/'analysis.json',analysis),intra=write(target/'strict-intra.json',ir))
        row=dict(previous_row,refs=refs,native_accesses=ar['native_accesses'],
             dynamic_sqlblocks=ar['dynamic_sqlblocks'],dynamic_uncovered_accesses=ar['dynamic_uncovered_native_accesses'],
             evidence_status=ar['dynamic_sqlblock_status'],intra_groups=ir['intra_groups'],
             intra_uncovered_accesses=ir['intra_uncovered_accesses'],intra_unknown_accesses=ir['intra_unknown_accesses'],
             intra_effective_units=ir['intra_effective_units'],all_accesses_mapped=proofs['all_accesses_mapped'],
             member_map_complete=proofs['member_map_complete'])
        write(target/'result.json',row);results.append(row)
        print(json.dumps({k:row[k] for k in ('case_id','native_accesses','dynamic_sqlblocks',
             'dynamic_uncovered_accesses','intra_effective_units','all_accesses_mapped')}),flush=True)
    assert sources==[ref(p) for p in (Path(__file__),Path(mapper.__file__),Path(analyze.__file__),ip)]
    print(json.dumps(write(out/'manifest.json',dict(passed=True,parent=ref(args.manifest),
         source_start_end=sources,rows=results,business_executions=0,compiler_executions=0,
         archive_transfers=0,original_evidence_unchanged=True))),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);main(p.parse_args())
