"""Release verified local duplicates for one successful, stopped Dec 6 cell.

This helper makes no remote calls.  The caller supplies the archive receipt
that was already verified by ``formal_archive.preserve``.  Original summaries,
maps, failure evidence, and the remote archive remain intact.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat


RETAIN = frozenset({
    'region-overhead-control.json', 'summary.json', 'closed.json', 'predeclared-workflows.json',
    'public-run-settings.json', 'compiled-catalog.json', 'restart.json',
    'metrics.json', 'block-evidence.json', 'release-receipt.json',
    'RESTORE-MAP.json', 'verified.json',
})
FAILURE_MARKERS = frozenset({'failed', 'failure', 'failures', 'error', 'errors',
                             'exception', 'exceptions', 'censored', 'partial'})


def _path_without_symlinks(value, *, require_exists=True):
    """Reject symlinks on the supplied path before canonicalizing it."""
    raw = os.path.abspath(os.fspath(value))
    candidate = Path(raw)
    current = Path(candidate.anchor)
    for part in candidate.parts[1:]:
        current = current / part
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            if require_exists:
                raise
            continue
        if stat.S_ISLNK(mode):
            raise ValueError(f"symlink path rejected: {current}")
    if require_exists and not candidate.exists():
        raise FileNotFoundError(candidate)
    return candidate.resolve(strict=require_exists)


def digest(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def _read_json(path):
    return json.loads(_path_without_symlinks(path).read_text())


def _atomic_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.tmp')
    if temporary.exists() or temporary.is_symlink():
        raise FileExistsError(temporary)
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def _cell_is_successful(sample, root, cell_id, owner):
    summary_path = sample / 'summary.json'
    closed_path = sample / 'closed.json'
    summary = _read_json(summary_path)
    closed = _read_json(closed_path)
    assert summary.get('passed') is True
    assert summary.get('native_and_physical_oracles_passed') is True
    assert summary.get('cell', {}).get('cell_id') == cell_id
    assert closed.get('owner') == owner and closed.get('sample') == str(sample)
    assert closed.get('measurement_finished') is True
    assert closed.get('services_stopped') is True and closed.get('HTTP_active') is False

    # The caller marks the stopped cell inactive before archival.  route and
    # activity receipts bind this root to the reservation owner.
    route = _read_json(root / 'route.json')
    activity = _read_json(root / 'activity.json')
    assert route.get('owner') == owner
    assert activity.get('owner') == owner and activity.get('active_cell') is None
    return summary, closed


def _is_failure_evidence(relative):
    return any(marker in part.lower() for part in relative.parts for marker in FAILURE_MARKERS)


def release(sample, archive_receipt_path, external_dir, owner, *, root, cell_id):
    """Release one cell's redundant public originals and local tar, in that order.

    ``sample`` must be exactly ``root/cell_id``.  The external journal is
    written outside that sample before any unlink.  All path components are
    checked for symlinks before resolution; the archive digest, restore-map
    digest, and member count must match the supplied verified receipt.
    """
    if not isinstance(cell_id, str) or not cell_id or Path(cell_id).name != cell_id:
        raise ValueError('cell_id must be a single path component')
    if not isinstance(owner, str) or not owner:
        raise ValueError('owner is required')

    root = _path_without_symlinks(root)
    sample = _path_without_symlinks(sample)
    external_dir = _path_without_symlinks(external_dir)
    receipt_path = _path_without_symlinks(archive_receipt_path)
    if not root.is_dir() or not sample.is_dir() or not external_dir.is_dir():
        raise ValueError('root, sample, and external_dir must be directories')
    if sample.parent != root or sample.name != cell_id:
        raise ValueError('sample must be exactly root/cell_id')
    if not external_dir.is_relative_to(root) or external_dir == sample or external_dir.is_relative_to(sample):
        raise ValueError('external_dir must be inside root and outside the sample')
    if not root.name.startswith('ttg-cost-model-accuracy-20261203-replacement-visit-'):
        raise ValueError('unexpected Dec 6 root namespace')

    summary, closed = _cell_is_successful(sample, root, cell_id, owner)
    receipt = _read_json(receipt_path)
    assert receipt.get('passed') is True
    assert receipt.get('owner') == owner
    assert receipt.get('local_originals_retained') is True
    assert receipt.get('local_archive_retained') is True

    map_path = _path_without_symlinks(receipt['restore_map'])
    archive_path = _path_without_symlinks(receipt['local_archive'])
    expected_archive_dir = root / (cell_id + '-archive')
    if receipt_path != expected_archive_dir / 'verified.json':
        raise ValueError('archive receipt is not the exact cell verified.json')
    if map_path.parent != expected_archive_dir or archive_path.parent != expected_archive_dir:
        raise ValueError('archive and restore map must belong to this exact cell')
    if archive_path.name != Path(receipt['archive']).name:
        raise ValueError('local and verified archive names differ')
    if not archive_path.name.startswith('cell-') or not archive_path.name.endswith('.tar.xz'):
        raise ValueError('unexpected local archive name')
    if archive_path.stat().st_size != receipt.get('archive_bytes'):
        raise ValueError('archive byte count differs from receipt')
    archive_sha = digest(archive_path)
    if archive_sha != receipt.get('sha256'):
        raise ValueError('archive SHA differs from verified receipt')

    map_sha = digest(map_path)
    if map_sha != receipt.get('manifest_sha256'):
        raise ValueError('restore map SHA differs from archive receipt')
    mapping = _read_json(map_path)
    if mapping.get('owner') != owner or mapping.get('original_sample') != str(sample):
        raise ValueError('restore map owner/sample binding mismatch')
    members = mapping.get('files')
    if not isinstance(members, list) or not members:
        raise ValueError('restore map has no verified members')
    if receipt.get('verified_members') != len(members):
        raise ValueError('verified member count differs from restore map')

    candidates = []
    seen_paths, seen_archive_paths = set(), set()
    for row in members:
        if not isinstance(row, dict):
            raise ValueError('malformed restore-map member')
        raw_path = row.get('original_path')
        path = _path_without_symlinks(raw_path)
        if path.parent != sample and not path.is_relative_to(sample):
            raise ValueError('restore-map path escapes the exact sample')
        if not path.is_file() or not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError('restore-map member is not a regular file')
        archive_member = row.get('archive_path')
        if not isinstance(archive_member, str) or not archive_member.startswith('sample/'):
            raise ValueError('invalid archived member path')
        if path in seen_paths or archive_member in seen_archive_paths:
            raise ValueError('duplicate restore-map member')
        seen_paths.add(path)
        seen_archive_paths.add(archive_member)
        if path.stat().st_size != row.get('bytes') or digest(path) != row.get('sha256'):
            raise ValueError(f'original member changed since archive: {path}')

        relative = path.relative_to(sample)
        # Keep all declared metadata and any failure/partial evidence. Only
        # exact public files in the verified archive can become candidates.
        if path.name in RETAIN or _is_failure_evidence(relative):
            continue
        candidates.append(dict(path=str(path), archive_path=archive_member,
                               bytes=row['bytes'], sha256=row['sha256']))

    journal = external_dir / (cell_id + '-release-journal.json')
    if journal.exists() or journal.is_symlink():
        raise FileExistsError(journal)
    state = dict(kind='dec6-successful-cell-release-v2', owner=owner,
        root=str(root), cell_id=cell_id, sample=str(sample),
        summary_sha256=digest(sample / 'summary.json'),
        restore_map_path=str(map_path), restore_map_sha256=map_sha,
        archive_receipt_path=str(receipt_path), archive=receipt,
        candidates=candidates, local_archive_path=str(archive_path),
        local_archive_sha256=archive_sha, status='prepared')
    _atomic_json(journal, state)

    # Recheck exact success/root bindings and every candidate before starting.
    _cell_is_successful(sample, root, cell_id, owner)
    if digest(sample / 'summary.json') != state['summary_sha256']:
        raise ValueError('summary changed after release journal was prepared')
    if digest(map_path) != map_sha:
        raise ValueError('restore map changed after release journal was prepared')
    for row in candidates:
        path = _path_without_symlinks(row['path'])
        if not path.is_relative_to(sample) or path.stat().st_size != row['bytes'] or digest(path) != row['sha256']:
            raise ValueError(f'candidate changed after release journal was prepared: {path}')

    for row in candidates:
        path = _path_without_symlinks(row['path'])
        if not path.is_relative_to(sample):
            raise ValueError('candidate escaped sample')
        path.unlink()
        state['status'] = 'releasing_public_members'
        state['released_member'] = row['archive_path']
        _atomic_json(journal, state)

    # Local tar is the final redundant raw object. Keep its receipt and map.
    archive_path = _path_without_symlinks(state['local_archive_path'])
    if digest(archive_path) != state['local_archive_sha256']:
        raise ValueError('local archive changed before final release')
    archive_path.unlink()
    state['status'] = 'released'
    state['local_archive_deleted'] = True
    state['remote_archive_retained'] = True
    state['summary_retained'] = (sample / 'summary.json').is_file()
    state['closed_retained'] = (sample / 'closed.json').is_file()
    state['restore_map_retained'] = map_path.is_file()
    state['failed_evidence_retained'] = True
    _atomic_json(journal, state)
    return dict(passed=True, journal=str(journal), cell_id=cell_id,
        candidates=len(candidates), local_archive_deleted=True,
        summary_retained=state['summary_retained'], closed_retained=state['closed_retained'],
        restore_map_retained=state['restore_map_retained'], remote_archive_retained=True,
        failed_cell_release=False)
