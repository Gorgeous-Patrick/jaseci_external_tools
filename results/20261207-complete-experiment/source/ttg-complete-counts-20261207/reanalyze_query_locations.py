"""Additive offline query-location repair; never reruns business or changes raw evidence."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'reproduction/ttg-cost-model-accuracy-20261203/execution'))
from formal_restore_runuser_v1 import restore_refs
from diagnose_first_base_mapping import _make_exact_restore_inputs
import analyze
import member_proofs


def ref(p):
    p = Path(p).resolve(strict=True)
    return dict(path=str(p), sha256=hashlib.sha256(p.read_bytes()).hexdigest())


def checked(r):
    assert ref(r['path']) == {k: r[k] for k in ('path', 'sha256')}
    return Path(r['path'])


def write(p, d):
    with p.open('x') as f:
        json.dump(d, f, indent=2)
        f.write('\n')
    return ref(p)


def main(args):
    out = args.output.resolve()
    assert out.parent == Path('/run/user/1007') and not out.exists()
    index = json.loads(args.index.read_text())
    assert index['passed'] and index['source_after_passed']
    assert index['final_status']['pg_status'] == 3 and index['final_status']['pid'] is None
    assert index['tunnel_exit'] == 0 and not index['cleanup_errors']
    plan = json.loads(checked(index['plan']).read_text())
    owner = json.loads(checked(plan['reservation']).read_text())['owner']
    ip = ROOT/'reproduction/ttg-complete-report-20261207/infer_intra_dynamic.py'
    spec = importlib.util.spec_from_file_location('strict_intra', ip)
    intra = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(intra)
    source_paths = [Path(__file__), args.catalog_wrapper, Path(analyze.__file__),
                    Path(member_proofs.__file__), ip]
    sources = [ref(p) for p in source_paths]
    out.mkdir(mode=0o700)
    (out/'cache').mkdir(); (out/'tmp').mkdir()
    rows = [r for r in index['rows'] if r['policy_mode'] == 'base' and
            (r['case_id'].startswith('deep/') or r['case_id'] == 'daytrader/holdings100')]
    if args.first_only:
        rows = rows[:1]
    else:
        assert len(rows) == 11
    results = []
    for n, row in enumerate(rows):
        case = row['case_id']
        cellout = out/f'case-{n:02d}'; cellout.mkdir()
        summary = json.loads(checked(row['summary']).read_text())
        oldcat = json.loads(checked(summary['compiled_catalog']).read_text())
        source = checked(oldcat['source_ref'])
        newcatpath = cellout/'compiled-catalog.json'
        argv = list(plan['launch_argv']) + [str(args.catalog_wrapper.resolve()),
                '--producer', plan['catalog_source']['path'],
                '--producer-sha256', plan['catalog_source']['sha256'],
                '--source', str(source), '--output', str(newcatpath)]
        for walker in oldcat['walkers']:
            if walker['walker_role'] == 'business_entry':
                argv += ['--walker', walker['walker']]
        env = dict(os.environ, **plan['environment'])
        env.update(TTG_CACHE_DIR=str(out/'cache'), TMPDIR=str(out/'tmp'), PYTHONDONTWRITEBYTECODE='1')
        with (cellout/'compiler.log').open('x') as log:
            proc = subprocess.run(argv, cwd=source.parent, env=env, stdout=log,
                                  stderr=subprocess.STDOUT, timeout=180)
        assert proc.returncode == 0, (case, 'catalog compile failed')
        newcat = json.loads(newcatpath.read_text())
        for field in ('source_ref', 'source_refs', 'source_sha256'):
            newcat[field] = oldcat[field]
        def without_maps(cat):
            d = json.loads(json.dumps(cat))
            for w in d['walkers']:
                for b in w['blocks']:
                    b.pop('member_source_map', None)
            return d
        assert without_maps(newcat) == without_maps(oldcat), (case, 'descriptor/source changed')
        newcatpath.write_text(json.dumps(newcat, indent=2)+'\n')
        catref = ref(newcatpath)
        # Successful capture rows may be carried from an older count plan.
        original_plan = row.get('continuation_plan_ref', index['plan'])
        inputs = cellout/'restore-inputs'; inputs.mkdir()
        allow, requested, archive = _make_exact_restore_inputs(
            dict(plan=original_plan), row, summary, inputs)
        materialized = sum(r['bytes'] for r in requested)
        assert archive['archive_bytes'] <= 16*1024**2 and materialized <= 256*1024**2
        staging = Path('/run/user/1007') / (
            f'ttg-cost-model-accuracy-20261203-{owner[:8]}-formal-analysis-queryloc-{out.name}-{n}')
        restored = restore_refs({k:allow[k] for k in ('path','sha256')}, requested, staging,
            max_archive_bytes=archive['archive_bytes'], max_materialized_bytes=materialized,
            max_total_staging_bytes=archive['archive_bytes']+materialized+1024**2,
            transfer_timeout_seconds=120)
        docs = {Path(r['original_ref']['path']).name: json.loads(checked(r['restored_ref']).read_text())
                for r in restored['restored']}
        raw = docs['count-observer-raw-g1.json']; ctl = docs['workflow-controller-receipt.json']
        assert ctl == summary['workflow'] and ctl['complete']
        wid = ctl['workflow_id']
        accesses = [e for e in raw['events'] if e.get('workflow_id') == wid and e['kind']=='native_access']
        snaps = [e['snapshot'] for e in raw['events'] if e.get('workflow_id') == wid and
                 e['kind']=='sql_block_snapshot' and e.get('snapshot_status')=='captured']
        proofs = member_proofs.build_member_proofs(newcat, snaps, accesses,
            source_ref=newcat['source_ref'], catalog_ref=catref)
        norm = analyze.normalize_raw_capture(raw, [ctl],
            member_proofs_by_workflow={wid:proofs['member_proofs']},
            member_map_complete_by_workflow={wid:proofs['member_map_complete']})
        analysis = analyze.analyze_capture(norm); ar = analysis['rows'][0]
        blocks = analyze.normalize_block_snapshots(snaps, proofs['member_proofs'],
            member_map_complete=proofs['member_map_complete'])
        ir = intra.derive(dict(norm['workflows'][0],complete=ctl['complete']), accesses,
            ar['dynamic_sqlblock_groups'] or [], blocks['templates'], proofs['member_proofs'])
        refs = dict(proofs=write(cellout/'member-proofs.json',proofs),
            analysis=write(cellout/'analysis.json',analysis),
            intra=write(cellout/'strict-intra.json',ir),catalog=catref,
            restore=ref(staging/'restore-receipt.json'))
        result = dict(case_id=case, original_summary=row['summary'], original_catalog=summary['compiled_catalog'],
            refs=refs, native_accesses=ar['native_accesses'],
            dynamic_sqlblocks=ar['dynamic_sqlblocks'],
            dynamic_uncovered_accesses=ar['dynamic_uncovered_native_accesses'],
            evidence_status=ar['dynamic_sqlblock_status'],
            intra_groups=ir['intra_groups'],
            intra_uncovered_accesses=ir['intra_uncovered_accesses'],
            intra_unknown_accesses=ir['intra_unknown_accesses'],
            intra_effective_units=ir['intra_effective_units'],
            all_accesses_mapped=proofs['all_accesses_mapped'],
            member_map_complete=proofs['member_map_complete'])
        results.append(result)
        write(cellout/'result.json', result)
        print(json.dumps(result),flush=True)
    assert sources == [ref(p) for p in source_paths]
    print(json.dumps(write(out/'manifest.json',dict(passed=True, source_start_end=sources,
        original_index=ref(args.index), rows=results, business_executions=0,
        original_evidence_unchanged=True))),flush=True)


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--index',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--catalog-wrapper',type=Path,required=True)
    p.add_argument('--first-only',action='store_true')
    main(p.parse_args())
