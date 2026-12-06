"""Disposable safety tests for release_cell; no remote or production paths."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import release_cell


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class ReleaseCellTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='release-cell-')
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.root = base / 'ttg-cost-model-accuracy-20261203-conditional-ablation-DEEP-test'
        self.root.mkdir()
        self.cell_id = 'formal-cell-dec6-deep-000-test-r0-probability'
        self.sample = self.root / self.cell_id
        self.sample.mkdir()
        self.owner = 'test-owner-1234'
        (self.root / 'route.json').write_text(json.dumps({'owner': self.owner}))
        (self.root / 'activity.json').write_text(json.dumps({'owner': self.owner, 'active_cell': None}))
        self.external = self.root
        self.raw = self.sample / 'events.jsonl'
        self.raw.write_text('{"event":"public raw"}\n')
        self.failed = self.sample / 'failed-attempt.json'
        self.failed.write_text('{"status":"preserve"}\n')
        self.summary = self.sample / 'summary.json'
        self.summary.write_text(json.dumps({'passed': True,
            'native_and_physical_oracles_passed': True,
            'cell': {'cell_id': self.cell_id}}) + '\n')
        self.closed = self.sample / 'closed.json'
        self.closed.write_text(json.dumps({'owner': self.owner, 'sample': str(self.sample),
            'measurement_finished': True, 'services_stopped': True,
            'HTTP_active': False}) + '\n')

        self.archive_dir = self.root / (self.cell_id + '-archive')
        self.archive_dir.mkdir()
        self.archive = self.archive_dir / 'cell-test.tar.xz'
        self.archive.write_bytes(b'disposable verified archive bytes')
        rows = []
        for path in (self.summary, self.closed, self.raw, self.failed):
            rows.append({'original_path': str(path),
                'archive_path': 'sample/' + path.name,
                'bytes': path.stat().st_size, 'sha256': sha(path)})
        mapping = {'owner': self.owner, 'original_sample': str(self.sample), 'files': rows}
        self.map_path = self.archive_dir / 'RESTORE-MAP.json'
        self.map_path.write_text(json.dumps(mapping, sort_keys=True) + '\n')
        self.receipt_path = self.archive_dir / 'verified.json'
        receipt = {'passed': True, 'owner': self.owner,
            'archive': '/remote/archive/cell-test.tar.xz',
            'local_archive': str(self.archive), 'archive_bytes': self.archive.stat().st_size,
            'sha256': sha(self.archive), 'restore_map': str(self.map_path),
            'manifest_sha256': sha(self.map_path), 'verified_members': len(rows),
            'local_originals_retained': True, 'local_archive_retained': True}
        self.receipt_path.write_text(json.dumps(receipt) + '\n')

    def call(self, *, sample=None, receipt=None, external=None):
        return release_cell.release(sample or self.sample, receipt or self.receipt_path,
            external or self.external, self.owner, root=self.root, cell_id=self.cell_id)

    def test_success_releases_only_raw_public_then_local_tar(self):
        result = self.call()
        self.assertTrue(result['passed'])
        self.assertTrue(result['local_archive_deleted'])
        self.assertFalse(self.raw.exists())
        self.assertTrue(self.failed.exists())
        self.assertTrue(self.summary.exists())
        self.assertTrue(self.closed.exists())
        self.assertTrue(self.map_path.exists())
        self.assertTrue(self.receipt_path.exists())
        self.assertFalse(self.archive.exists())
        journal = Path(result['journal'])
        self.assertTrue(journal.is_relative_to(self.root))
        self.assertFalse(journal.is_relative_to(self.sample))
        state = json.loads(journal.read_text())
        self.assertEqual(state['status'], 'released')
        self.assertEqual(state['cell_id'], self.cell_id)

    def test_bad_archive_sha_rejects_before_any_unlink(self):
        receipt = json.loads(self.receipt_path.read_text())
        receipt['sha256'] = '0' * 64
        self.receipt_path.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, 'archive SHA'):
            self.call()
        self.assertTrue(self.raw.exists())
        self.assertTrue(self.archive.exists())
        self.assertFalse((self.root / (self.cell_id + '-release-journal.json')).exists())

    def test_outside_sample_binding_rejected(self):
        other = self.root / 'other-cell'
        other.mkdir()
        with self.assertRaisesRegex(ValueError, 'exactly root/cell_id'):
            self.call(sample=other)
        self.assertTrue(self.raw.exists())
        self.assertTrue(self.archive.exists())

    def test_symlink_member_rejected_before_resolution(self):
        target = self.sample / 'real-events.jsonl'
        target.write_text('real bytes\n')
        link = self.sample / 'linked-events.jsonl'
        link.symlink_to(target.name)
        mapping = json.loads(self.map_path.read_text())
        mapping['files'].append({'original_path': str(link),
            'archive_path': 'sample/linked-events.jsonl', 'bytes': target.stat().st_size,
            'sha256': sha(target)})
        self.map_path.write_text(json.dumps(mapping) + '\n')
        receipt = json.loads(self.receipt_path.read_text())
        receipt['manifest_sha256'] = sha(self.map_path)
        receipt['verified_members'] = len(mapping['files'])
        # Keep the archive digest valid; the path guard is the failing condition.
        self.receipt_path.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, 'symlink path rejected'):
            self.call()
        self.assertTrue(self.raw.exists())
        self.assertTrue(self.archive.exists())


if __name__ == '__main__':
    unittest.main()
