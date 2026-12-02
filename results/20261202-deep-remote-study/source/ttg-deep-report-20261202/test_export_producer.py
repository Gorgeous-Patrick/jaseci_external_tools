"""Focused standard-library-only accounting/partial-status producer checks."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

path=Path(__file__).with_name('export_to_report_v5.py')
spec=importlib.util.spec_from_file_location('deep_saved_metrics_export',path)
producer=importlib.util.module_from_spec(spec);spec.loader.exec_module(producer)


class Checks(unittest.TestCase):
    def primary(self,walls=(1.,2.,3.)):
        p={field:0 for field in producer.METRIC_FIELDS.values()}
        p.update(HTTP_ms=list(walls),HTTP_requests=len(walls),HTTP_sum_ms=sum(walls),first_HTTP_ms=walls[0],
            later_HTTP_sum_ms=sum(walls[1:])if len(walls)>1 else None,
            sql_data=7,sql_control=5,sql_other=1,sql_statements_sent=13,
            statements_completed=10,statements_error=1,statements_skipped=2,wait_cycles=4,
            protocol_sum_ns=9000000,protocol_union_ns=7000000)
        return p

    def test_exact_actual_field_mapping_keeps_sent_status_and_unique_intervals(self):
        v=producer.metric_values(self.primary())
        self.assertEqual((v['data_SQL'],v['control_SQL'],v['other_SQL'],v['total_SQL_SENT']),(7,5,1,13))
        self.assertEqual((v['SQL_completed'],v['SQL_error'],v['SQL_skipped']),(10,1,2))
        self.assertEqual((v['send_ready_exchanges'],v['DB_sum_ms'],v['DB_union_ms']),(4,9.,7.))
        self.assertEqual((v['first_HTTP_ms'],v['later_HTTP_sum_ms']),(1.,5.))

    def test_one_query_has_no_later_HTTP_and_no_fake_zero(self):
        self.assertIsNone(producer.metric_values(self.primary((4.,)))['later_HTTP_sum_ms'])
        self.assertIsNone(producer.stats([None]*5));self.assertIsNone(producer.stats([]))

    def test_partial_n_vector_and_extremes_are_not_promoted_to_five(self):
        s=producer.stats([9.,1.,5.]);self.assertEqual(s['n'],3)
        self.assertEqual((s['values'],s['median'],s['min'],s['max']),([9.,1.,5.],5.,1.,9.))
        self.assertIsNone(producer.stats([7])['stdev'])

    def test_timeout_and_failed_warmup_remain_terminal_despite_accepted_prefix(self):
        correct=dict(native_status='accepted');index=dict(status='complete',source_after_passed=True)
        self.assertEqual(producer.terminal_status(correct,index,[dict(native_status='timeout')],3),'timeout')
        self.assertEqual(producer.terminal_status(correct,index,[dict(native_status='failed_business',phase='excluded_warmup')],5),'failed_business')
        self.assertEqual(producer.terminal_status(correct,index,[],3),'partial_primary')
        self.assertEqual(producer.terminal_status(correct,index,[],5),'complete')

    def test_incomplete_parent_is_not_success_only_n5(self):
        self.assertEqual(producer.terminal_status(dict(native_status='accepted'),dict(status='failed'),[],5),'partial_primary')
        self.assertEqual(producer.terminal_status(None,None,[],0),'not_run')
        self.assertEqual(producer.terminal_status(dict(native_status='failed_business'),None,[],0),'failed_correctness')

    def test_reference_comparison_uses_path_sha_not_extra_metadata_equality(self):
        with tempfile.TemporaryDirectory()as directory:
            p=Path(directory)/'small.json';p.write_text('{"real": true}')
            ref=dict(producer.reference(p),files_checked=32)
            actual,_=producer.read(ref);self.assertEqual(actual,dict(real=True))
            p.write_text('{}')
            with self.assertRaises(AssertionError):producer.read(ref)


if __name__=='__main__':unittest.main()
