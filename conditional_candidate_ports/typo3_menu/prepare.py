"""Native suite adapter, constructed graph and reference for typo3_menu."""
import sys
from ..common import Candidate, Graph, SIZES, op, tree_tables

APP = "typo3_menu"
NODES = ("MenuPage",)
EDGES = ("MenuChild",)
HELPERS = ("TypoMenuVisit",)
SPECS = ((4, 3), (5, 4), (6, 4))


def operations(scale):
    depth = SPECS[SIZES.index(scale)][1]
    current = "root" + "/1" * (depth - 1)
    return [op(name, target, "TypoMenuRead", expand_all=expand, always_open=extra,
               show_substate=state, max_level=depth)
            for name, target, expand, extra, state in [
                ("active", current, False, [], False),
                ("active_with_state", current, False, [], True),
                ("pinned", current, False, ["root/0"], True),
                ("home", "root", False, [], False),
                ("expand_all", current, True, [], True)]]


def make_fixture(scale="moderate", seed=42):
    width, depth = SPECS[SIZES.index(scale)]
    g = Graph()
    g.node("root", "MenuPage", parent_id="", position=0, caption="Home", enabled=True)
    g.edge("@actor", "SuiteEntry", "root")
    parents = ["root"]
    for level in range(1, depth + 1):
        layer = []
        for parent in parents:
            for pos in range(width):
                key = f"{parent}/{pos}"
                g.node(key, "MenuPage", parent_id=parent, position=pos, caption=f"Menu {key}",
                       enabled=not (level % 2 == 0 and pos == width - 1))
                g.edge(parent, "MenuChild", key)
                layer.append(key)
        parents = layer
    return g.finish(APP, scale, seed, width=width, depth=depth)


def validate_fixture(f):
    pages, kids = tree_tables(f, "MenuPage", "MenuChild")
    for op_data in operations(f["metadata"]["scale"]):
        page = op_data["target_key"]
        while page:
            assert pages[page]["enabled"]
            page = pages[page]["parent_id"]
    return dict(pages=len(pages), active_children=sum(row["enabled"] for row in pages.values()) - 1)


def reference(f, operation):
    data, kids = tree_tables(f, "MenuPage", "MenuChild")
    current, b = operation["target_key"], operation["body"]
    # The page table supplies the path. Never infer ancestry from spelling.
    active_ids = set(b["always_open"])
    page = current
    while page:
        active_ids.add(page)
        page = data[page]["parent_id"]

    def emit(parent, depth):
        rows = []
        for child in kids[parent]:
            if not child["enabled"]:
                continue
            key = child["key"]
            active = key in active_ids
            rows.append(dict(page=key, parent=parent, title=child["caption"], level=depth,
                             active=active, current=current == key,
                             submenu_state=b["show_substate"] and any(c["enabled"] for c in kids[key])))
            if depth < b["max_level"] and (b["expand_all"] or active):
                rows.extend(emit(key, depth + 1))
        return rows
    return {"rows": emit("root", 1)}


def adapter(app=APP, scale="moderate", seed=42):
    return Candidate(sys.modules[__name__], app, scale, seed)


def prepare_case(app, scale, seed, directory):
    return adapter(app, scale, seed).prepare_case(app, scale, seed, directory)
