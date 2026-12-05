import copy
import tempfile
import unittest
from pathlib import Path
from .fixtures import make_fixture
from .oracle import reference, validate_fixture
from .prepare import adapter


class PortfolioTests(unittest.TestCase):
    def test_scale_and_repeated_symbols_keep_holding_multiplicity(self):
        for scale, count in [('empty',0),('holdings10',10),('holdings100',100)]:
            f=make_fixture(scale); validate_fixture(f); r=reference(f)
            self.assertEqual(len(r['rows']), count)
            self.assertEqual(len({x['holding_id'] for x in r['rows']}), count)
            if count:
                self.assertLess(len({x['symbol'] for x in r['rows']}), count)

    def test_wrong_relationship_cannot_pass_fixture_validation(self):
        f=make_fixture(); f['edges'][0]['target']='quote:6'
        with self.assertRaises(AssertionError): validate_fixture(f)

    def test_unselected_rows_do_not_change_portfolio(self):
        f=make_fixture(); old=reference(f)
        next(n for n in f['nodes'] if n['id']=='holding:10')['fields']['quantity']=100000
        self.assertEqual(reference(f),old)

    def test_prepare_preserves_business_prefix_and_refuses_reuse(self):
        a=adapter()
        with tempfile.TemporaryDirectory() as d:
            a.prepare_case('daytrader','holdings10',42,d)
            self.assertTrue((Path(d)/'server.jac').read_bytes().startswith(
                (Path(__file__).parent/'app/server.jac').read_bytes()))
            with self.assertRaises(ValueError): a.prepare_case('daytrader','holdings10',42,d)

    def test_oracle_rejects_duplicate_or_changed_report_rows(self):
        a=adapter()
        class Client:
            def one_report(self,x): return x
        good=reference(a.fixture); a.compare(Client(),None,good)
        bad=copy.deepcopy(good); bad['rows'][1]=bad['rows'][0]
        with self.assertRaises(AssertionError): a.compare(Client(),None,bad)


if __name__=='__main__': unittest.main()
