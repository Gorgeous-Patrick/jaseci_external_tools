"""Build the requested partial Chinese report from frozen derived tables only.

No native/DB/ledger/SQL reads. Bulk artifacts remain RAM-backed. Optional NEW
workspace delivery is capped at16MiB and preserves every existing artifact.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import zipfile

from prepare_partial_inputs import prepare
from render_partial_zh import render


CAP = 16 * 1024**2


def ref(path):
    path = Path(path).resolve()
    return dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                bytes=path.stat().st_size)


def save(path, value):
    with path.open('x') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')
    return ref(path)


def build(export, expected_sha, output, delivery=None, independent=None):
    export, output = Path(export).resolve(), Path(output).resolve()
    assert ref(export)['sha256'] == expected_sha
    assert export.stat().st_size <= 32 * 1024**2
    assert output.is_relative_to('/dev/shm') and not output.exists()
    output.mkdir(mode=0o700)
    crosscheck = None
    if independent is not None:
        independent = Path(independent).resolve()
        assert ref(independent)['sha256'] == '96ea8c05f18bed1e00b73112b035144fc994b4adb1d0a3fcd49bae219b0d4ff4'
        original = json.loads(export.read_text())
        rows = {(r['case_id'], r['policy']): r for r in
                original['tables']['whole_policy_rows'] if r['phase'] == 'evaluation'}
        compared = []
        for case in json.loads(independent.read_text())['rows']:
            for mode in ('off', 'always', 'probability'):
                actual = rows[(case['case_id'], mode)]
                assert actual['n_processes'] == 3
                assert math.isclose(actual['estimate'], case[mode + '_ms'],
                                    rel_tol=1e-12, abs_tol=1e-8)
                compared.append(dict(case_id=case['case_id'], policy=mode,
                    producer_ms=actual['estimate'], independent_ms=case[mode + '_ms']))
        assert len(compared) == 63
        crosscheck = save(output / 'numeric-crosscheck.json', dict(passed=True,
            export=ref(export), independent=ref(independent), points=compared,
            scope='All21 complete-case primary points ×3 policies; saved derivatives only, no original-summary reread.'))
    adapter = prepare(export, output / 'adapter')
    rendered = render(output / 'adapter/report-inputs.json', output / 'slides', previews=True)
    full = output / 'adapter/full-tables'
    archive = output / 'tables.zip'
    members = sorted(full.glob('*.csv')) + sorted(full.glob('*.json'))
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
        for member in members:
            z.write(member, member.name)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for member in members:
            assert hashlib.sha256(z.read(member.name)).hexdigest() == ref(member)['sha256']
    sources = [ref(Path(__file__))] + [ref(Path(__file__).with_name(n)) for n in
                ('prepare_partial_inputs.py', 'render_partial_zh.py')]
    chosen = [output / 'slides/ttg-cost-model-partial-zh.pdf',
              full / 'inventory_rows.csv', full / 'whole_policy_rows.csv', archive,
              output / 'slides/report-manifest.json', output / 'slides/layout-checks.json',
              output / 'slides/figure-inputs.json']
    if crosscheck is not None:
        chosen.append(output / 'numeric-crosscheck.json')
    total = sum(p.stat().st_size for p in chosen)
    receipt = dict(passed=True, partial=True, accepted_cells=317, planned_cells=705,
        input=ref(export), source=sources, adapter=adapter, render=rendered,
        independent_numeric_crosscheck=crosscheck,
        chosen_outputs=[ref(p) for p in chosen], chosen_bytes=total,
        delivery_cap_bytes=CAP, previews_RAM_only=True, native_jobs=0,
        scope='Frozen partial derived tables only; no native/data replay or old-output deletion.')
    if delivery is not None:
        delivery = Path(delivery).resolve()
        workspace = Path('/home/baichuan/jaseci').resolve()
        assert delivery.is_relative_to(workspace) and not delivery.exists()
        assert total + 128 * 1024 <= CAP
        free = shutil.disk_usage(workspace).free
        assert free > total + 128 * 1024
        delivery.mkdir(mode=0o755, parents=True)
        delivered = []
        for source in chosen:
            target = delivery / source.name
            shutil.copyfile(source, target)
            assert ref(source)['sha256'] == ref(target)['sha256']
            delivered.append(ref(target))
        receipt.update(delivery=str(delivery), delivered=delivered,
                       workspace_free_before_copy=free,
                       report_only_copy_not_native_guard_waiver=True)
        final = save(delivery / 'delivery-manifest.json', receipt)
        assert sum(p.stat().st_size for p in delivery.iterdir()) <= CAP
    else:
        final = save(output / 'delivery-proposal.json', receipt)
    print(json.dumps(final, ensure_ascii=False), flush=True)
    return final


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', required=True, type=Path)
    parser.add_argument('--export-sha', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--delivery', type=Path)
    parser.add_argument('--independent', type=Path)
    args = parser.parse_args()
    build(args.export, args.export_sha, args.output, args.delivery, args.independent)
