"""Run the prepared business walkers with the local Jac implementation."""
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID
from urllib.parse import urlsplit

from jaclang import JacRuntimeInterface as Jac
from jaclang.runtime.runtime import JacRuntime
from jaclang.runtime.context import CallState
from jaclang.compiler.frontend.constant import EdgeDir

base = Path.cwd().resolve()
sys.path.insert(0, str(base))
db = bool(os.environ.get('JAC_DB_URL'))
if db and urlsplit(os.environ['JAC_DB_URL']).hostname != '127.0.0.1':
    raise ValueError("Smoke tests must use the private local database")
os.environ['TTG_DATASET'] = str(base / 'dataset')
server, = Jac.jac_import('server', str(base))
fixture = json.loads((base / 'dataset/fixture.json').read_text())
expected = json.loads((base / 'expected.json').read_text())
operations = json.loads((base.parent / 'operations.json').read_text())


@contextmanager
def session():
    ctx = Jac.create_j_context(None, str(base) if db else '', str(base / 'server.jac'))
    token = JacRuntime.push_request_context(ctx)
    try:
        assert (ctx.mem.store is not None) == db
        yield ctx
        assert not ctx.diagnostics, ctx.diagnostics
    finally:
        try:
            ctx.close()
        finally:
            JacRuntime.reset_request_context(token)


def report(ctx, walker, target):
    state = CallState()
    token = ctx.call_state.set(state)
    try:
        Jac.spawn(walker, target)
        assert not ctx.diagnostics
        assert state.reports.qsize() == 1
        return state.reports.get_nowait()
    finally:
        ctx.call_state.reset(token)


def run(ctx, op, target):
    # Observe only public graph expressions. No SQL/packet inference.
    batches = []
    entries = []
    def observe(frame, event, arg):
        if (event == 'call' and op['walker'] == 'ContaoNavigation'
                and frame.f_code.co_name == 'display'
                and isinstance(frame.f_locals.get('self'), server.NavigationVisit)):
            entries.append(frame.f_locals['here'].key)
        if event != 'call' or frame.f_code.co_name != 'refs':
            return
        path = frame.f_locals.get('path')
        if not getattr(path, 'hops', None):
            return
        hop = path.hops[0]
        if hop.edge in (getattr(server, 'MenuChild', None), getattr(server, 'NavChild', None),
                        getattr(server, 'HasItem', None), getattr(server, 'SubAssembly', None)) and hop.edge:
            role = hop.edge.__name__
            if role == 'NavChild' and hop.dir == EdgeDir.OUT.value and entries:
                # The expansion starts at the active page. A hasSubpages probe
                # starts at its children, even when there is only one sibling.
                # validate_batches independently checks every origin in order.
                if path.edges_only or [obj.key for obj in path.origin] != [entries[-1]]:
                    role = 'NavChild.exists'
            batches.append([role, 'out' if hop.dir == EdgeDir.OUT.value else 'in',
                            [obj.key for obj in path.origin]])

    previous = sys.getprofile()
    sys.setprofile(observe)
    try:
        got = report(ctx, getattr(server, op['walker'])(**op['body']), target)
    finally:
        sys.setprofile(previous)
    assert batches
    if "--audit" not in sys.argv:
        validate_batches(op, got, batches, entries)
    with (base.parent / 'access.jsonl').open('a') as stream:
        print(json.dumps(dict(op=op['op_id'], batches=batches, entries=entries)), file=stream)
    assert got == expected[op['op_id']], (op['op_id'], str(got)[:300])
    print('Jac', op['op_id'], len(got.get('rows', [])), 'OK')


def validate_batches(op, got, batches, entries):
    if op['walker'] == 'TypoMenuRead':
        # A full sibling probe and a later single-parent expansion may overlap.
        # Derive the ordered read batches independently from the output tree.
        data = {n['id']: n['fields'] for n in fixture['nodes']}
        root = op['target_key']
        reads = []
        while data[root]['parent_id']:
            reads.append(['MenuChild', 'in', [root]])
            root = data[root]['parent_id']
        rows = expected[op['op_id']]['rows']
        menus = {}
        for row in rows:
            menus.setdefault(row['parent'], []).append(row['page'])
        body = op['body']
        def expand(key):
            reads.append(['MenuChild', 'out', [key]])
            if body['show_substate'] and key in menus:
                reads.append(['MenuChild', 'out', menus[key]])
        if body['max_level'] > 0:
            expand(root)
        for row in rows:
            if row['level'] >= body['max_level'] or not (body['expand_all'] or row['active']):
                continue
            if body['show_substate'] and not row['submenu_state']:
                continue
            expand(row['page'])
        assert batches == reads, (op['op_id'], batches[:5], reads[:5], len(batches), len(reads))
        return
    flattened = [(role, direction, key) for role, direction, keys in batches for key in keys]
    assert len(flattened) == len(set(flattened)), "Repeated origin on the same directed relationship"
    if op["walker"] == "ContaoNavigation":
        # Derive the expected trace from the reference output and the fixture.
        # Rejected candidates enter the walker but may never issue a children read.
        root = op["target_key"]
        data = {n["id"]: n["fields"] for n in fixture["nodes"]}
        visible = {r["page"] for r in expected[op["op_id"]]["rows"]}
        kids = {}
        for page in sorted(data.values(), key=lambda x: x["position"]):
            if page["published"] and not page["hidden"]:
                kids.setdefault(page["parent_id"], []).append(page["key"])
        target, expected_batches, expected_entries = root, [], []
        while data[target]["parent_id"] and not data[target]["restricted"]:
            expected_batches.append(["NavChild", "in", [target]])
            target = data[target]["parent_id"]
        limit = op["body"]["max_level"]
        def check(key, level):
            expected_entries.append(key)
            pages = kids.get(key, [])
            if level and (key not in visible or not pages or (limit and level >= limit)):
                return
            expected_batches.append(["NavChild", "out", [key]])
            if pages and (not limit or level + 1 < limit):
                expected_batches.append(["NavChild.exists", "out", pages])
            for page in pages:
                check(page, level + 1)
        check(root, 0)
        assert entries == expected_entries, (op["op_id"], entries[:10], expected_entries[:10])
        assert batches == expected_batches, (op["op_id"], batches[:4], expected_batches[:4])


def verify(mapping):
    with session() as ctx:
        got = report(ctx, server.SuiteInspect(mapping=mapping), Jac.root())
        actor = got["actor"]
        assert actor in got["root_ids"]
        assert got["nodes"] == {n["id"]: dict(type=n["type"], fields=n["fields"])
                                for n in fixture["nodes"]}
        assert sorted((n["key"], n["type"], n["owner"]) for n in got["physical_nodes"]) == sorted(
            (n["id"], n["type"], actor) for n in fixture["nodes"])
        def ordered(rows):
            return sorted(json.dumps(row, sort_keys=True) for row in rows)
        assert ordered(got["edges"]) == ordered(
            dict(e, owner=actor, undirected=False) for e in fixture["edges"])
        print("Graph verified", len(got["nodes"]), len(got["edges"]))


if "--verify" in sys.argv:
    verify(json.loads((base.parent / 'mapping.json').read_text())['mapping'])
    sys.exit(0)

with session() as ctx:
    if not db:
        objects = {'@actor': Jac.root()}
        for row in fixture['nodes']:
            objects[row['id']] = getattr(server, row['type'])(**row['fields'])
        for edge in fixture['edges']:
            Jac.connect(objects[edge['source']], objects[edge['target']],
                        getattr(server, edge['type'])(**edge.get('fields', {})))
        for op in operations:
            run(ctx, op, objects[op['target_key']])
    else:
        actor = str(ctx.user_root.id)
        mapping = report(ctx, server.SuiteImport(roots={'user:0': actor}), Jac.root())
        (base.parent / 'mapping.json').write_text(json.dumps({
            'actor': actor, 'mapping': {k: str(UUID(v)) for k, v in mapping.items()}}))
if db:
    verify(mapping)
    for op in operations:
        with session() as ctx:
            run(ctx, op, Jac.get_object(mapping[op['target_key']]))
