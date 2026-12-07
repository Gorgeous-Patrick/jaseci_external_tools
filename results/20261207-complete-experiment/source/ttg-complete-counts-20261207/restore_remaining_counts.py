"""Restore only accepted remaining Base count evidence for offline proof joins."""
import argparse
import json
from pathlib import Path
from reanalyze_query_locations import checked, ref, write, restore_refs
from diagnose_first_base_mapping import _make_exact_restore_inputs


def main(args):
    index=json.loads(args.index.read_text())
    assert index['passed'] and index['source_after_passed']
    assert index['final_status']['pg_status']==3 and index['tunnel_exit']==0
    out=args.output.resolve(); assert out.parent==Path('/run/user/1007') and not out.exists()
    out.mkdir(mode=0o700)
    rows=[r for r in index['rows'] if r['policy_mode']=='base' and
          any(x in r['case_id'] for x in ('openmrs','composite','ofbiz','odoo'))]
    assert len(rows)==4,[r['case_id'] for r in rows]
    results=[]
    for n,row in enumerate(rows):
        summary=json.loads(checked(row['summary']).read_text())
        dest=out/f'case-{n}';dest.mkdir()
        allow,requested,archive=_make_exact_restore_inputs(index,row,summary,dest)
        total=sum(r['bytes'] for r in requested)
        assert total<256*1024**2 and archive['archive_bytes']<16*1024**2
        staging=Path('/run/user/1007')/f'ttg-cost-model-accuracy-20261203-bed03b8a-formal-analysis-final-count-{n}'
        receipt=restore_refs({k:allow[k] for k in ('path','sha256')},requested,staging,
            max_archive_bytes=archive['archive_bytes'],max_materialized_bytes=total,
            max_total_staging_bytes=archive['archive_bytes']+total+1024**2,transfer_timeout_seconds=120)
        assert receipt['passed']
        results.append(dict(case_id=row['case_id'],summary=row['summary'],
             catalog=summary['compiled_catalog'],restore=ref(staging/'restore-receipt.json')))
        print(json.dumps(dict(case_id=row['case_id'],restored_bytes=total)),flush=True)
    print(json.dumps(write(out/'manifest.json',dict(passed=True,index=ref(args.index),
        source=ref(Path(__file__)),rows=results,business_executions=0))),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--index',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);main(p.parse_args())
