"""Contao hard-limit navigation cases, independent of the Jac dispatch code."""
import unittest
from copy import deepcopy

if __package__:
    from .test_fidelity import adapter, by_page, contao, fields
else:
    from test_fidelity import adapter, by_page, contao, fields


def inheritance_cases(port):
    """Test-only changes. Preserve the five normal operations and tree sizes."""
    pages = fields(port.fixture)
    pages["root"].update(restricted=True, groups=["staff"])
    pages["root/1"].update(restricted=True, groups=["partner"])
    pages["root/2"].update(restricted=True, groups=[])
    pages["root/3"].update(restricted=True, groups=["-1"])
    # Found by the direct query, but its children are all hidden or unpublished.
    for page in pages.values():
        if page["parent_id"] == "root/0/1":
            page.update(hidden=page["position"] % 2 == 0, published=page["position"] % 2 == 0)
    for edge in port.fixture["edges"]:
        if edge["type"] == "NavChild":
            child = pages[edge["target"]]
            edge["fields"].update(published=child["published"], hidden=child["hidden"])
    for name, target, member, groups, show, depth in [
        ("no_groups", "root", True, [], False, 0),
        ("member_show", "root", True, [], True, 0),
        ("guest_ignores_claimed_groups", "root", False, ["staff"], False, 0),
        ("two_levels", "root", True, ["staff", "partner"], False, 2),
        ("closest_allow", "root/1/0", True, ["partner"], False, 0),
        ("closest_deny", "root/1/0", True, ["staff"], False, 0),
        ("from_empty_restriction", "root/2", True, ["staff"], False, 0),
        ("no_published_children", "root/0/1", True, [], True, 0),
        ("leaf_start", "root/0/0/0", False, [], True, 0),
    ]:
        port.operations.append(contao.op(name, target, "ContaoNavigation", member=member,
                                         group_ids=groups, show_protected=show, max_level=depth))
    port.shape = contao.validate_fixture(port.fixture)


class ContaoEntryTests(unittest.TestCase):
    def setUp(self):
        self.port = adapter(contao.APP, "moderate")
        inheritance_cases(self.port)

    def rows(self, name):
        return by_page(self.port, name)

    def test_root_is_context_and_nearest_restriction_wins(self):
        rows = self.rows("staff")
        self.assertNotIn("root", rows)
        self.assertTrue(rows["root/0/0/0"]["protected"])
        self.assertNotIn("root/1", rows)
        self.assertIn("root/1/0/0", self.rows("closest_allow"))
        self.assertNotIn("root/1/0/0", self.rows("closest_deny"))
        self.assertIn("root/1/0/1", self.rows("closest_deny"))

    def test_prune_and_override_at_custom_start(self):
        # At the site root, even an authorized grandchild cannot reopen a
        # rejected branch. Configuring the branch itself as the menu root is different.
        self.assertFalse(any(k.startswith("root/2/") for k in self.rows("staff")))
        rows = self.rows("from_empty_restriction")
        self.assertNotIn("root/2/0", rows)
        self.assertIn("root/2/1", rows)
        self.assertIn("root/2", self.rows("member_show"))
        self.assertFalse(self.rows("no_groups"))

    def test_guest_and_member_are_distinct(self):
        self.assertIn("root/3/0", self.rows("guest"))
        self.assertNotIn("root/3", self.rows("staff"))
        self.assertEqual(self.rows("guest"), self.rows("guest_ignores_claimed_groups"))
        self.assertIn("root/4", self.rows("public_menu"))
        self.assertNotIn("root/4", self.rows("member_show"))

    def test_hard_limits_and_empty_start(self):
        self.assertEqual(list(self.rows("one_level")), ["root/0", "root/1"])
        self.assertEqual(max(r["level"] for r in self.rows("two_levels").values()), 2)
        self.assertFalse(self.rows("no_published_children"))
        self.assertFalse(self.rows("leaf_start"))

    def test_opaque_keys_and_order(self):
        fixture = deepcopy(self.port.fixture)
        source, replacement = "root/0", "not-a-path"
        for node in fixture["nodes"]:
            if node["id"] == source:
                node["id"] = node["fields"]["key"] = replacement
            if node["fields"]["parent_id"] == source:
                node["fields"]["parent_id"] = replacement
        for e in fixture["edges"]:
            for k in ("source", "target"):
                if e[k] == source:
                    e[k] = replacement
            if e["fields"].get("parent_id") == source:
                e["fields"]["parent_id"] = replacement
        fixture["nodes"].reverse()
        fixture["edges"].reverse()
        contao.validate_fixture(fixture)
        staff = next(o for o in self.port.operations if o["op_id"] == "staff")
        rows = contao.reference(fixture, staff)["rows"]
        self.assertEqual([r["page"] for r in rows[:3]], [replacement, "root/0/0", "root/0/0/0"])
