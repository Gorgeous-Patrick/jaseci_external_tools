"""Native suite adapter, constructed graph and reference for contao_navigation."""
import sys
from ..common import Candidate, Graph, SIZES, op, project, tree_tables

APP = "contao_navigation"
NODES = ("NavPage",)
EDGES = ("NavChild",)
HELPERS = ("NavigationVisit",)


def operations(scale):
    return [op(name, "root", "ContaoNavigation", member=member, group_ids=groups,
               show_protected=show, max_level=limit)
            for name, member, groups, show, limit in [
                ("guest", False, [], False, 0),
                ("staff", True, ["staff"], False, 0),
                ("partner", True, ["partner"], False, 0),
                ("public_menu", False, [], True, 0),
                ("one_level", True, ["staff", "partner"], False, 1)]]


def make_fixture(scale="moderate", seed=42):
    width, depth = ((5, 2), (5, 3), (5, 4))[SIZES.index(scale)]
    g = Graph()
    g.node("root", "NavPage", parent_id="", position=0, title="Site", published=True,
           hidden=False, guest_only=False, restricted=False, groups=[])
    g.edge("@actor", "SuiteEntry", "root")
    parents = ["root"]
    for level in range(1, depth + 1):
        layer = []
        for i, parent in enumerate(parents):
            for rank in range(width):
                key = f"{parent}/{rank}"
                published = not (level > 1 and i % 5 == 0 and rank == 4)
                hidden = level > 1 and i % 4 == 2 and rank == 2
                group = {1: ["staff"], 2: ["partner"], 3: ["staff", "admin"]}.get(rank, [])
                g.node(key, "NavPage", parent_id=parent, position=rank,
                       title=f"Page {key}", published=published, hidden=hidden,
                       guest_only=rank == 4, restricted=bool(group), groups=group)
                g.edge(parent, "NavChild", key, parent_id=parent, published=published, hidden=hidden)
                layer.append(key)
        parents = layer
    return g.finish(APP, scale, seed, width=width, depth=depth)


def validate_fixture(f):
    data, kids = tree_tables(f, "NavPage", "NavChild")
    for e in f["edges"]:
        if e["type"] == "NavChild":
            page = data[e["target"]]
            assert e["fields"] == {k: page[k] for k in ("parent_id", "published", "hidden")}
    return dict(pages=len(data), nonleaf=sum(bool(rows) for rows in kids.values()))


def reference(f, operation):
    _, kids = tree_tables(f, "NavPage", "NavChild")
    b = operation["body"]
    groups = set(b["group_ids"]) if b["member"] else set()
    todo = [(child, 1) for child in reversed(kids[operation["target_key"]])]
    rows = []
    while todo:
        page, depth = todo.pop()
        if (page["hidden"] or not page["published"] or
                (page["guest_only"] and b["member"]) or
                (page["restricted"] and not b["show_protected"] and groups.isdisjoint(page["groups"]))):
            continue
        rows.append(dict(page=page["key"], parent=page["parent_id"], title=page["title"],
                         protected=page["restricted"], level=depth))
        if b["max_level"] == 0 or depth < b["max_level"]:
            todo.extend((c, depth + 1) for c in reversed(kids[page["key"]]))
    return {"rows": rows}


def adapter(app=APP, scale="moderate", seed=42):
    return Candidate(sys.modules[__name__], app, scale, seed)


def prepare_case(app, scale, seed, directory):
    return adapter(app, scale, seed).prepare_case(app, scale, seed, directory)
