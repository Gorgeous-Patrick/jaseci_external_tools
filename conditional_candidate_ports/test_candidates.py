"""Offline reference and preparation checks. No database or Jac runtime imports."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from .contao_navigation import prepare as nav
from .typo3_menu import prepare as typo
from .woocommerce_variations import prepare as woo
from .odoo_stock_routes import prepare as stock
from .common import SIZES


def results(module):
    f = module.make_fixture("small")
    return {o["op_id"]: module.reference(f, o) for o in module.operations("small")}


class Candidates(unittest.TestCase):
    def test_prepare_all(self):
        for module in (nav, typo, woo, stock):
            for scale in SIZES:
                with self.subTest(app=module.APP, scale=scale), TemporaryDirectory() as d:
                    a = module.adapter(scale=scale)
                    metadata = a.prepare_case(module.APP, scale, 42, d)
                    server = (Path(d) / "server.jac").read_text()
                    self.assertNotIn("%NODES%", server)
                    self.assertNotIn("%EDGES%", server)
                    self.assertEqual(metadata["fixture_metadata"]["classification"], "candidate_unverified")
                    self.assertEqual(json.loads((Path(d) / "dataset/fixture.json").read_text()),
                                     module.make_fixture(scale, 42))
                    expected = json.loads((Path(d) / "expected.json").read_text())
                    reversed_fixture = deepcopy(a.fixture)
                    reversed_fixture["nodes"].reverse()
                    reversed_fixture["edges"].reverse()
                    for op in a.operations:
                        self.assertIn("walker " + op["walker"] + " ", server)
                        self.assertEqual(module.reference(reversed_fixture, op), expected[op["op_id"]])
                    with self.assertRaises(FileExistsError):
                        a.prepare_case(module.APP, scale, 42, d)

    def test_navigation_prunes_parent_before_descendants(self):
        data = results(nav)
        guest = [r["page"] for r in data["guest"]["rows"]]
        self.assertEqual(guest, ["root/0", "root/0/0", "root/4", "root/4/0", "root/4/4"])
        staff = [r["page"] for r in data["staff"]["rows"]]
        self.assertIn("root/3/1", staff)
        self.assertNotIn("root/4", staff)
        self.assertNotIn("root/2/0", staff)
        self.assertEqual([r["page"] for r in data["one_level"]["rows"]],
                         ["root/0", "root/1", "root/2", "root/3"])
        self.assertNotIn("root/2/2", [r["page"] for r in data["public_menu"]["rows"]])

    def test_visibility_index_cannot_diverge(self):
        f = nav.make_fixture("small")
        edge = next(e for e in f["edges"] if e["type"] == "NavChild")
        edge["fields"]["hidden"] = not edge["fields"]["hidden"]
        with self.assertRaises(AssertionError):
            nav.validate_fixture(f)

    def test_current_path_and_sibling_state(self):
        data = results(typo)
        rows = data["active"]["rows"]
        self.assertEqual([r["page"] for r in rows if r["active"]], ["root/1", "root/1/1"])
        self.assertEqual([r["page"] for r in rows if r["current"]], ["root/1/1"])
        self.assertEqual([len(data[k]["rows"]) for k in ("home", "active", "pinned", "expand_all")],
                         [4, 11, 14, 64])
        self.assertTrue(all(r["submenu_state"] == (r["level"] < 3)
                            for r in data["active_with_state"]["rows"]))
        self.assertEqual([dict(r, submenu_state=False) for r in data["active_with_state"]["rows"]], rows)

    def test_media_filter_fallback_and_order(self):
        data = results(woo)
        self.assertEqual(data["sold_out"]["rows"], [])
        self.assertEqual([r["key"] for r in data["stock_only"]["rows"]],
                         ["item-0", "item-10", "item-15"])
        self.assertEqual(len(data["include_out_of_stock"]["rows"]), 13)
        rows = data["unfiltered"]["rows"]
        self.assertEqual(len(rows), 16)
        self.assertEqual([r["image_id"] for r in rows[:3]], ["item-0-own", "item-1-detail", "item-parent"])
        self.assertEqual(rows[1]["gallery"], ["/media/item-1-detail.jpg", "/media/item-shared.jpg"])
        self.assertEqual(rows[6]["price_cents"], -1)

    def test_missing_attachment_edge(self):
        f = woo.make_fixture("small")
        f["edges"].remove(next(e for e in f["edges"] if e["source"] == "item-1" and
                               e["target"] == "item-shared"))
        with self.assertRaises(AssertionError):
            woo.validate_fixture(f)

    def test_rule_choice_and_depth(self):
        data = results(stock)
        self.assertEqual(data["no_match"]["rules"], [])
        self.assertEqual(data["stock"]["rules"], ["0-stock-10"])
        self.assertEqual(data["generic"]["rules"], ["0-fallback-5"])
        self.assertEqual(data["buy"]["rules"], ["0-buy-10"])
        self.assertEqual(data["through"]["rules"], [f"{i}-standard-10" for i in range(4)])
        self.assertEqual(data["two_steps"]["rules"], ["0-fast-10", "1-stock-10"])

    def test_rule_cycle(self):
        f = stock.make_fixture("small")
        edge = next(e for e in f["edges"] if e["source"] == "1-standard-10")
        edge["target"] = "loc0"
        stock.validate_fixture(f)
        op = next(o for o in stock.operations("small") if o["op_id"] == "through")
        with self.assertRaisesRegex(ValueError, "loop"):
            stock.reference(f, op)


if __name__ == "__main__":
    unittest.main()
