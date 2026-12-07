"""Count acceptance requires quiescence; cancellation is not prefetch success."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from controller_receipt import _ref, make_receipt


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        source = root / 'source.jac'
        source.write_text('// fixture')
        metadata = root / 'metadata.json'
        metadata.write_text('{}')
        self.metadata_ref = _ref(metadata)
        self.workflow = dict(case_id='case', app='app', scale='small', repeat_id=0,
            process_id=42, workflow_id='wf', policy_mode='base', fixture_sha256='fixture',
            input_fingerprint='inputs', business_source_roots=[str(root)],
            business_source_refs=[_ref(source)], source_reuse_receipt_ref=self.metadata_ref,
            expected_operation_ids=['op'])
        raw = root / 'raw.json'
        raw.write_text(json.dumps(dict(schema='ttg-complete-counts-observer-raw-v1',
            server_pid=42, events=[], event_count=0, dropped=0,
            scope_started={'wf': ['op']}, scope_completed={'wf': ['op']})))
        self.raw_ref = _ref(raw)
        raw.with_name('raw.json.complete.json').write_text(json.dumps(dict(
            schema='ttg-complete-counts-raw-export-commit-v1', export_passed=True,
            raw_name='raw.json', raw_sha256=self.raw_ref['sha256'], server_pid=42)))

    def receipt(self, statuses, *, pending=0, count=None, correct=True):
        jobs = [dict(job_id=str(i), status=status) for i, status in enumerate(statuses)]
        row = dict(operation_id='op', response_completed=True, http_status=200,
            parse_status='passed', drain_status='passed', post_response_drain=dict(
                pending=pending, observed_pool_futures=len(jobs) if count is None else count,
                pool_jobs=jobs))
        return make_receipt(copy.deepcopy(self.workflow), [row],
            correctness_by_operation={'op': correct}, raw_capture_ref=self.raw_ref,
            catalog_ref=self.metadata_ref, member_proofs_ref=None, member_map_complete=False)

    def test_terminal_cancellations_preserve_status_and_accept_complete_capture(self):
        statuses = ['finished', 'native_cancelled_result', 'cancelled_before_start']
        result = self.receipt(statuses)
        self.assertTrue(result['complete'])
        self.assertEqual([j['status'] for j in result['operation_receipts'][0]['pool_jobs']], statuses)

    def test_errors_unknown_and_pending_are_not_quiescent_success(self):
        for status in ['error_returned', 'running', 'timeout', None]:
            with self.subTest(status=status):
                self.assertFalse(self.receipt([status])['complete'])
        self.assertFalse(self.receipt(['native_cancelled_result'], pending=1)['complete'])
        self.assertFalse(self.receipt(['finished'], count=2)['complete'])

    def test_off_requires_zero_jobs_even_when_cancelled(self):
        self.workflow['policy_mode'] = 'off'
        self.assertTrue(self.receipt([])['complete'])
        self.assertFalse(self.receipt(['cancelled_before_start'])['complete'])

    def test_business_failure_is_not_masked_by_terminal_jobs(self):
        self.assertFalse(self.receipt(['native_cancelled_result'], correct=False)['complete'])


if __name__ == '__main__':
    unittest.main()
