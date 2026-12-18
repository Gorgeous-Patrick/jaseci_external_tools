"""Native sibling batches must not publish a one-origin result."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from jaclang.compiler.driver.program import JacProgram
from jaclang.compiler.frontend import unitree as u
from jaclang.runtime.ttg_dependencies import compile_checkpoint_plan
from jaclang.runtime.ttg_visit_dependencies import compile_visit_certificate
from jaclang.runtime.ttg_visit_region_rows import validate_visit_rows

SOURCE = """
node Item { has label: str, tags: list[str], enabled: bool; }
edge Links {}
walker Walk {
    has use_probe: bool, labels: set[str] = set();
    can step with Item entry {
        for tag in here.tags {
            if tag == "blocked" { return; }
        }
        items = [->:Links:->[?:Item, enabled == True]];
        items.sort(key=lambda (p: Item) { p.label; });
        if self.use_probe and items {
            more = [items ->:Links:->[?:Item, enabled == True]];
            for other in more { self.labels.add(other.label); }
        }
        visit : 0 : items;
    }
}
"""

def compile_code(source):
    with TemporaryDirectory() as tmp:
        file = Path(tmp) / "frontier.jac"
        file.write_text(source)
        program = JacProgram()
        module = program.compile(str(file), no_cgen=True)
        if program.errors_had:
            raise AssertionError([str(e) for e in program.errors_had])
        return next(a for a in module.get_all_sub_nodes(u.Archetype) if a.name.value=="Walk")


class FrontierTest(unittest.TestCase):
    def test_native_batch_is_not_a_second_single_origin_rule(self):
        arch = compile_code(SOURCE)
        diag = []
        cert = compile_visit_certificate(arch, diag)
        self.assertIsNotNone(cert, diag)
        self.assertEqual(len(cert["rules"]), 1)
        self.assertEqual(cert["native_batches"][0]["origin_rule"], 0)
        self.assertEqual(cert["primitive_fields"]["Item"]["tags"], "list[str]")
        self.assertEqual(cert["rules"][0]["native_sort"], "label")
        plan = compile_checkpoint_plan(arch)["access_plan"]
        self.assertEqual(len(plan["sql_blocks"]), 1)
        self.assertEqual(len(plan["sql_regions"]), 1)

    def test_outside_batch_grammar(self):
        for old, new in [
            ("self.labels.add(other.label);", "other.enabled = False;"),
            ("self.labels.add(other.label);", "visit more;"),
            ("self.labels.add(other.label);", "self.labels.add(other.label); self.labels.add(other.label);"),
            ("more = [items", "more = [self.labels"),
            ("more = [items ->:Links:->[?:Item, enabled == True]]", "more = [items ->:Links:->[?:Item, enabled == False]]"),
            ("for tag in here.tags", "here.tags.append(\"x\"); for tag in here.tags"),
            ("visit : 0 : items;", "visit : 0 : more;"),
        ]:
            with self.subTest(change=new):
                self.assertIn(old, SOURCE)
                self.assertIsNone(compile_visit_certificate(compile_code(SOURCE.replace(old, new))))

    def test_validate_string_list(self):
        cert = compile_visit_certificate(compile_code(SOURCE))
        uid = uuid4()
        bindings = {"Item": {"module": "app", "fields": cert["primitive_fields"]["Item"]}}
        def validate(tags):
            fields = {"archetype": {"enabled": True, "label": "leaf", "tags": tags}}
            rows = [(uid,None,None,None,None,None,None,fields,None,"Item","app",0)]
            return validate_visit_rows(cert, rows, bindings, uid, {}, 8)
        self.assertEqual(validate(["one","two"])[0], {(uid,0): ()})
        for invalid in (1, "one", ["ok", 1], None, {"key": "a"}):
            with self.assertRaises(ValueError):
                validate(invalid)

    def test_group_order_complete_only(self):
        from jaclang.runtime.ttg_visit_region_runtime import _batch_alias
        a,b,c,e,f = [uuid4() for _ in range(5)]
        props = {a:{"pos":2}, b:{"pos":1}}
        pairs = [(a,e),(b,f),(a,f)]
        groups = {(a,0): ((c,e), (c,f))}
        def alias(limit=20):
            return _batch_alias(pairs,0,groups,props,"pos",limit)
        self.assertIsNone(alias())
        groups[b,0] = ()
        self.assertEqual(alias(), ((str(b),str(a)), ((c,e),(c,f))))
        groups[b,0] = ((b,e),)
        self.assertEqual(alias()[1], ((b,e),(c,e),(c,f)))
        self.assertIsNone(alias(2))

    def test_completed_preorder_only(self):
        from jaclang.runtime.ttg_visit_region_runtime import VisitRegionTrace
        from jaclang.runtime.ttg_sqlregion import VisitCountModel
        cert = compile_visit_certificate(compile_code(SOURCE))
        self.assertTrue(cert['depth_profile'])
        queue = compile_visit_certificate(compile_code(SOURCE.replace('visit : 0 : items','visit items')))
        self.assertNotIn('depth_profile', queue)
        model = VisitCountModel(min_samples=1)
        def train(events,complete):
            trace=VisitRegionTrace(cert,model,"ctx")
            for n in events:
                trace.entry(cert['visits'][0]['ability'])
                if n is not None:
                    trace.inserted(n)
                    trace.confirm(0)
            trace.finish(complete)
            return trace.profile()
        self.assertEqual(train([2,1,None], True), ([],[]))
        self.assertEqual(train([2,1,None,None], False), ([],[]))
        self.assertEqual(train([2,1,None,None], True), ([1,0.5,0],[1,2,1]))
