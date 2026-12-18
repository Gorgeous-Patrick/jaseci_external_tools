"""Seeded physical graphs and suite adapter shared by four unclassified ports."""
from collections import defaultdict
from pathlib import Path
from random import Random
import json
import shutil

ROOT = Path(__file__).resolve().parent
SIZES = ("small", "moderate", "larger")


def op(name, target, walker, **body):
    return dict(op_id=name, target_key=target, walker=walker, body=body)


class Graph:
    def __init__(self):
        self.nodes = {}
        self.edges = []

    def node(self, key, kind, **fields):
        if not key or key in self.nodes or key == "@actor":
            raise ValueError(key)
        self.nodes[key] = dict(id=key, type=kind, fields=dict(key=key, **fields))
        return key

    def edge(self, source, kind, target, **fields):
        self.edges.append(dict(source=source, type=kind, target=target, fields=fields))

    def finish(self, app, scale, seed, **metadata):
        if scale not in SIZES or seed != 42:
            raise ValueError("Use a declared scale and seed 42")
        nodes, edges = list(self.nodes.values()), list(self.edges)
        rng = Random(seed)
        rng.shuffle(nodes)
        rng.shuffle(edges)
        return dict(nodes=nodes, edges=edges, metadata=dict(
            app=app, scale=scale, seed=seed, nodes=len(nodes), edges=len(edges),
            constructed=True, production_frequency_claim=False,
            classification="candidate_unverified", **metadata))


def project(fixture, types):
    """Validate graph shape and project to keyed tables independent of storage order."""
    data = {n["id"]: n["fields"] for n in fixture["nodes"]}
    kinds = {n["id"]: n["type"] for n in fixture["nodes"]}
    assert len(data) == len(fixture["nodes"]) and "@actor" not in data
    assert all(k == row["key"] for k, row in data.items())
    kinds["@actor"] = "Root"
    out = defaultdict(list)
    unique = set()
    for e in fixture["edges"]:
        src, role, dst = e["source"], e["type"], e["target"]
        assert (kinds[src], kinds[dst]) == types[role]
        assert (src, role, dst) not in unique
        unique.add((src, role, dst))
        out[src, role].append(dst)
    reached, todo = set(), ["@actor"]
    by_src = defaultdict(list)
    for src, _, dst in unique:
        by_src[src].append(dst)
    while todo:
        key = todo.pop()
        if key not in reached:
            reached.add(key)
            todo.extend(by_src[key])
    assert reached == set(kinds)
    return data, out


def tree_tables(fixture, kind, edge):
    data, out = project(fixture, {"SuiteEntry": ("Root", kind), edge: (kind, kind)})
    assert out["@actor", "SuiteEntry"] == ["root"]
    kids = defaultdict(list)
    for key, page in data.items():
        if key != "root":
            assert page["parent_id"] in data
            kids[page["parent_id"]].append(page)
    for key in data:
        kids[key].sort(key=lambda p: p["position"])
        assert len({p["position"] for p in kids[key]}) == len(kids[key])
        assert sorted(p["key"] for p in kids[key]) == sorted(out[key, edge])
    return data, kids


SETUP = """
import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph(%NODES%, %EDGES%, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
"""


def registry(names):
    return "{" + ", ".join(f'"{n}": {n}' for n in names) + "}"


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False)


class Candidate:
    def __init__(self, module, app, scale, seed):
        if app != module.APP:
            raise ValueError(app)
        self.module = module
        self.app, self.scale, self.seed = app, scale, seed
        self.fixture = module.make_fixture(scale, seed)
        self.operations = module.operations(scale)
        self.shape = module.validate_fixture(self.fixture)
        ids = {n["id"] for n in self.fixture["nodes"]}
        assert all(o["target_key"] in ids for o in self.operations)
        assert len({o["op_id"] for o in self.operations}) == len(self.operations)

    def prepare_case(self, app, scale, seed, directory):
        import hashlib

        def ref(path):
            return dict(path=str(path.resolve()), sha256=hashlib.sha256(path.read_bytes()).hexdigest())

        assert (app, scale, seed) == (self.app, self.scale, self.seed)
        src = Path(self.module.__file__).resolve().parent
        directory = Path(directory).resolve()
        directory.mkdir(parents=True, exist_ok=True)
        if any(directory.iterdir()):
            raise FileExistsError(directory)
        server = src / "app/server.jac"
        setup = SETUP.replace("%NODES%", registry(self.module.NODES)).replace(
            "%EDGES%", registry((*self.module.EDGES, "SuiteEntry")))
        (directory / "server.jac").write_text(server.read_text() + setup)
        importer = ROOT.parent / "conditional_business_suite/dspace_admin_inheritance/app/native_suite.py"
        shutil.copyfile(importer, directory / "native_suite.py")
        dataset = directory / "dataset"
        dataset.mkdir()
        path = dataset / "fixture.json"
        path.write_text(canonical(self.fixture) + "\n")
        expected = {o["op_id"]: self.module.reference(self.fixture, o) for o in self.operations}
        (directory / "expected.json").write_text(canonical(expected) + "\n")
        return dict(source_dir=str(directory), environment={"TTG_DATASET": str(dataset)},
                    fixture_metadata=dict(self.fixture["metadata"], validated=self.shape,
                                          fixture=ref(path), business_source=ref(server),
                                          adapter=ref(Path(__file__)), oracle=ref(src / "prepare.py"),
                                          importer=ref(importer), provenance=ref(ROOT / "README.md"),
                                          catalog_helper_walkers=list(self.module.HELPERS)),
                    operations=self.operations)

    def setup(self, client):
        root = client.one_report(client.walker("SuiteRoot", {}, phase="setup"))
        mapping = client.one_report(client.walker("SuiteImport", {"roots": {"user:0": root}}, phase="setup"))
        assert set(mapping) == {n["id"] for n in self.fixture["nodes"]}
        return dict(root=root, mapping=mapping)

    def compare(self, client, operation, envelope, context=None):
        actual = client.one_report(envelope)
        assert canonical(actual) == canonical(self.module.reference(self.fixture, operation)), operation["op_id"]
        return dict(passed=True, operation=operation["op_id"])

    def verify(self, client, context, phase):
        actual = client.one_report(client.walker("SuiteInspect", {"mapping": context["mapping"]}, phase=phase))
        actor = str(context["root"]).replace("-", "")
        assert actual["actor"] == actor and actor in actual["root_ids"]
        nodes = self.fixture["nodes"]
        assert canonical(actual["nodes"]) == canonical({n["id"]: dict(type=n["type"], fields=n["fields"]) for n in nodes})
        assert sorted((n["key"], n["type"], n["owner"]) for n in actual["physical_nodes"]) == sorted(
            (n["id"], n["type"], actor) for n in nodes)
        assert sorted(map(canonical, actual["edges"])) == sorted(
            canonical(dict(e, owner=actor, undirected=False)) for e in self.fixture["edges"])
        return dict(passed=True, phase=phase, nodes=len(nodes), edges=len(actual["edges"]))
