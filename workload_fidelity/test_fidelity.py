"""Functional expectations independent of walker dispatch and SQL plans."""
import ast
from collections import defaultdict
import hashlib
import json
from types import SimpleNamespace
import unittest

if __package__:
    from .prepare import adapter, contao, erp, typo
else:
    from prepare import adapter, contao, erp, typo


def fields(fixture):
    return {n["id"]: n["fields"] for n in fixture["nodes"]}


def by_page(port, name):
    op = next(o for o in port.operations if o["op_id"] == name)
    rows = port.module.reference(port.fixture, op)["rows"]
    assert len(rows) == len({r["page"] for r in rows})
    return {r["page"]: r for r in rows}


def contao_edges(port):
    """Smoke-only edge cases under a custom starting container."""
    data = fields(port.fixture)
    data["root/1/0/3"].update(restricted=True, groups=[])
    for name, group, show, member in [
        ("sub_staff", ["staff"], False, True),
        ("sub_partner", ["partner"], False, True),
        ("sub_show", [], True, True),
        ("sub_guest", [], False, False),
    ]:
        port.operations.append(contao.op(name, "root/1/0", "ContaoNavigation",
                                         group_ids=group, member=member,
                                         show_protected=show, max_level=0))
    contao.validate_fixture(port.fixture)


def typo_edges(port):
    data = fields(port.fixture)
    for page in data.values():
        if page["parent_id"] == "root/0":
            page["enabled"] = False
    typo.validate_fixture(port.fixture)


class MenuTests(unittest.TestCase):
    def test_inherited_department(self):
        port = adapter(contao.APP, "departments")
        rows = by_page(port, "staff")
        self.assertTrue(rows["root/1/0/0"]["protected"])
        self.assertFalse(rows["root/0/0/0"]["protected"])
        self.assertNotIn("root/2", rows)
        self.assertNotIn("root/2/1", rows)
        self.assertNotIn("root/0/4", by_page(port, "public_menu"))
        self.assertEqual(list(by_page(port, "one_level")), ["root/0", "root/1", "root/2"])

    def test_custom_container_inheritance_and_override(self):
        port = adapter(contao.APP, "moderate")
        contao_edges(port)
        self.assertEqual(list(by_page(port, "sub_staff")), ["root/1/0/0", "root/1/0/1"])
        self.assertEqual(list(by_page(port, "sub_partner")), ["root/1/0/2"])
        self.assertFalse(by_page(port, "sub_guest"))
        self.assertTrue(all(r["protected"] for r in by_page(port, "sub_show").values()))
        self.assertIn("root/1/0/3", by_page(port, "sub_show"))
        self.assertNotIn("root/1/0/4", by_page(port, "sub_show"))

    def test_guest_only_even_with_show_protected(self):
        port = adapter(contao.APP, "small")
        staff = next(o for o in port.operations if o["op_id"] == "staff")
        staff["body"]["show_protected"] = True
        self.assertIn("root/2", by_page(port, "staff"))
        self.assertNotIn("root/4", by_page(port, "staff"))

    def test_pinned_active_not_current(self):
        port = adapter(typo.APP, "small")
        rows = by_page(port, "pinned")
        self.assertEqual([p for p in rows if rows[p]["active"]],
                         ["root/0", "root/1", "root/1/1"])
        self.assertEqual([p for p in rows if rows[p]["current"]], ["root/1/1"])
        self.assertIn("root/0/0", rows)
        self.assertFalse(rows["root/0/0"]["active"])
        self.assertFalse(by_page(port, "expand_all")["root/0"]["active"])

    def test_no_enabled_child(self):
        port = adapter(typo.APP, "small")
        typo_edges(port)
        rows = by_page(port, "pinned")
        self.assertTrue(rows["root/0"]["active"])
        self.assertFalse(rows["root/0"]["submenu_state"])
        self.assertNotIn("root/0/0", rows)

    def test_opaque_ancestor(self):
        port = adapter(typo.APP, "small")
        f = port.fixture
        for n in f["nodes"]:
            if n["id"] == "root/1":
                n["id"] = n["fields"]["key"] = "unrelated-key"
            if n["fields"]["parent_id"] == "root/1":
                n["fields"]["parent_id"] = "unrelated-key"
        for e in f["edges"]:
            for key in ("source", "target"):
                if e[key] == "root/1":
                    e[key] = "unrelated-key"
        typo.validate_fixture(f)
        self.assertTrue(by_page(port, "active")["unrelated-key"]["active"])


def upstream_cost(fixture, operation):
    """Execute the two original ERPNext functions with projected Frappe reads."""
    source = (erp.HERE / 'upstream-source.txt').read_bytes()
    provenance = json.loads((erp.HERE / 'provenance.json').read_text())
    assert hashlib.sha256(source).hexdigest() == provenance['source_sha256']
    tree = ast.parse(source)
    tree.body = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name in
                 ('_get_unit_operating_cost', 'get_op_cost_from_sub_assemblies')]
    assert len(tree.body) == 2
    data = fields(fixture)
    children = defaultdict(list)
    target = {}
    for edge in fixture['edges']:
        if edge['type'] == 'HasItem':
            children[edge['source']].append(edge['target'])
        elif edge['type'] == 'SubAssembly':
            target[edge['source']] = edge['target']
    visited, queried = set(), set()

    def cached(kind, key, cols, as_dict):
        assert (kind, cols, as_dict) == ('BOM', ['operating_cost', 'quantity'], True)
        assert key not in visited
        visited.add(key)
        return SimpleNamespace(**data[key])

    def get_all(kind, filters, fields):
        key = filters['parent']
        assert kind == 'BOM Item' and fields == ['bom_no', 'stock_qty']
        assert filters == dict(parent=key, parenttype='BOM', docstatus=1, bom_no=('is', 'set'))
        assert key not in queried
        queried.add(key)
        return [SimpleNamespace(bom_no=target[item], stock_qty=data[item]['stock_qty'])
                for item in children[key] if item in target and data[item]['docstatus'] == 1]

    scope = dict(frappe=SimpleNamespace(get_cached_value=cached, get_all=get_all), flt=float)
    exec(compile(tree, 'bom.py', 'exec'), scope)
    cost = scope['get_op_cost_from_sub_assemblies'](
        operation['target_key'], operation['body']['initial_cost'])
    assert visited == queried
    return cost, len(visited)


class CostTests(unittest.TestCase):
    def test_upstream_numeric_kernel(self):
        for scale, count in [('small', 7), ('moderate', 63), ('larger', 255)]:
            port = adapter(erp.APP, scale)
            self.assertEqual([o['op_id'] for o in port.operations], ['root', 'subassembly', 'bom_6'])
            for op in port.operations:
                value, reached = upstream_cost(port.fixture, op)
                self.assertEqual(value, erp.reference(port.fixture, op)['operating_cost'])
                if op['op_id'] == 'root':
                    self.assertEqual(reached, count)
                if op['op_id'] == 'bom_6':
                    self.assertEqual(op['target_key'], 'bom:6')
                    self.assertEqual(reached, (count + 1) // 4 - 1)

    def test_invalid_quantities(self):
        f = erp.make_fixture('small')
        for q in [0, -1, True, float('nan'), float('inf')]:
            fields(f)['bom:0']['quantity'] = q
            with self.assertRaises(ValueError):
                erp.validate_fixture(f)


if __name__ == '__main__':
    unittest.main()
