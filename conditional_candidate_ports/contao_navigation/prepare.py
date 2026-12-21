"""Native suite adapter, constructed graph and reference for contao_navigation."""
import sys
from ..common import Candidate, Graph, SIZES, op, tree_tables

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
    assert data["root"]["parent_id"] == ""
    for key, page in data.items():
        assert key == page["key"]
        assert type(page["groups"]) is list and all(type(g) is str for g in page["groups"])
    for e in f["edges"]:
        if e["type"] == "NavChild":
            page = data[e["target"]]
            assert e["fields"] == {k: page[k] for k in ("parent_id", "published", "hidden")}
    return dict(pages=len(data), nonleaf=sum(bool(rows) for rows in kids.values()))


def reference(f, operation):
    # Recompute effective permissions from the page table, independently of
    # the walker's inherited state, visit order and batched lookahead.
    data, kids = tree_tables(f, "NavPage", "NavChild")
    b = operation["body"]
    # The upstream member-group voter reserves -1 for anonymous visitors.
    # Ordinary fixture labels are symbolic aliases for positive group IDs.
    groups = set(b["group_ids"]) if b["member"] else {"-1"}

    def restriction(page):
        while not page["restricted"]:
            if not page["parent_id"]:
                return None
            page = data[page["parent_id"]]
        return set(page["groups"])

    def render(parent, level):
        for page in kids[parent]:
            if page["hidden"] or not page["published"]:
                continue
            if page["guest_only"] and b["member"]:
                continue
            allowed = restriction(page)
            if allowed is not None and not b["show_protected"] and groups.isdisjoint(allowed):
                continue
            yield dict(page=page["key"], parent=parent, title=page["title"],
                       protected=allowed is not None, level=level)
            if not b["max_level"] or level < b["max_level"]:
                yield from render(page["key"], level + 1)

    return {"rows": list(render(operation["target_key"], 1))}


def adapter(app=APP, scale="moderate", seed=42):
    if scale not in ("departments", "open"):
        return Candidate(sys.modules[__name__], app, scale, seed)
    # Retain the published shape and role labels from the December 18 adapter.
    port = Candidate(sys.modules[__name__], app, "larger", seed)
    for node in port.fixture["nodes"]:
        page = node["fields"]
        level = page["key"].count("/")
        role = (None, "staff", "partner", "editor", "admin")[page["position"]] if level in (1, 2) else None
        page.update(guest_only=False, groups=[role] if role else [],
                    restricted=scale == "departments" and bool(role))
    port.fixture["metadata"].update(scale=scale, underlying_scale="larger",
                                     scenario=scale, role_levels=[1, 2])
    port.scale = scale
    port.shape = validate_fixture(port.fixture)
    return port


def prepare_case(app, scale, seed, directory):
    return adapter(app, scale, seed).prepare_case(app, scale, seed, directory)
