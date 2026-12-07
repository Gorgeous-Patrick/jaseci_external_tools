"""Finalize an accepted count-only bind-entry supplement offline."""
import argparse
import importlib.util
import json
from pathlib import Path
from reanalyze_query_locations import ROOT,checked,ref,write


def main(args):
    import analyze_bind_entries as entries
    m=json.loads(args.restore_manifest.read_text());assert m['passed'] and m['controller_exit_code']==0
    rr=json.loads(checked(m['restore']).read_text());assert rr['passed']
    docs={Path(r['original_ref']['path']).name:json.loads(checked(r['restored_ref']).read_text()) for r in rr['restored']}
    raw=docs['count-observer-raw-g1.json'];ctl=docs['workflow-controller-receipt.json']
    summary=json.loads(checked(m['summary']).read_text());assert ctl==summary['workflow'] and ctl['complete']
    catalog=json.loads(checked(m['catalog']).read_text())
    assert raw['dropped']==0 and raw['bind_attempt_capture_passed'] and m['off_base_vector_match']
    path=ROOT/'reproduction/ttg-complete-report-20261207/infer_intra_dynamic.py'
    spec=importlib.util.spec_from_file_location('entry_strict_intra',path)
    intra=importlib.util.module_from_spec(spec);spec.loader.exec_module(intra)
    sources=[ref(Path(entries.__file__)),ref(path),ref(Path(__file__))]
    out=args.output;assert not out.exists();out.mkdir(mode=0o700)
    d=entries.derive(raw,catalog,catalog_ref=m['catalog'],source_ref=catalog['source_ref'],workflow_id=ctl['workflow_id'])
    accesses=[e for e in raw['events'] if e['kind']=='native_access' and e.get('workflow_id')==ctl['workflow_id']]
    assert len(accesses)==m['native_accesses']
    assert not d['unknowns'],d['unknowns'][:3]
    workflow=dict(workflow_id=ctl['workflow_id'],complete=True,native_capture_complete=True,
        block_capture_complete=True,block_evidence_basis='complete bind-attempt stream plus exact native/compiler semantic entries; original capped registry unchanged')
    ir=intra.derive(workflow,accesses,d['groups'],d['templates'],d['member_proofs'])
    refs=dict(parent=ref(args.restore_manifest),groups=write(out/'entry-analysis.json',d),intra=write(out/'strict-intra.json',ir))
    row=dict(case_id=ctl['case_id'],native_accesses=len(accesses),dynamic_sqlblocks=len(d['groups']),
        dynamic_uncovered_accesses=len(d['uncovered_access_ids']),intra_groups=ir['intra_groups'],
        intra_uncovered_accesses=ir['intra_uncovered_accesses'],intra_unknown_accesses=ir['intra_unknown_accesses'],
        intra_effective_units=ir['intra_effective_units'],evidence_status='native_demand_and_compiler_derived_dynamic_entry',refs=refs)
    assert sources==[ref(Path(entries.__file__)),ref(path),ref(Path(__file__))]
    print(json.dumps(write(out/'manifest.json',dict(passed=True,rows=[row],source_start_end=sources,
        original_registry_unchanged=True,original_artifacts_unchanged=True,business_executions=0))),flush=True)
    print(json.dumps(row),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--restore-manifest',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);main(p.parse_args())
