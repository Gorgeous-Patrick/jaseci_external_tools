"""DB-free oracle/fixture regressions; no Jac import or native claims."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from .fixtures import make_fixture, operations
from .oracle.reference import graph_reference, reference, relational, validate_fixture
from .prepare import prepare_case, verify


class WikiFixtureTests(unittest.TestCase):
    def setUp(self):
        self.fixture = make_fixture()
        self.operation = operations()[0]

    def test_all_page_keys_two_independent_references(self):
        proof = validate_fixture(self.fixture)
        self.assertEqual(proof['nodes'], 775)
        self.assertEqual(proof['domain_edges'], 640)
        result, path = reference(self.fixture, self.operation)
        self.assertEqual((result['pageId'], result['revisionId'], result['textId']), (1001, 100015, 900023))
        self.assertEqual(path['graph_path'], ['page:0', 'revision:0:2', 'text:0:2'])

    def test_latest_pointer_not_maximum_or_first_history(self):
        changed = copy.deepcopy(self.fixture)
        next(n for n in changed['nodes'] if n['id'] == 'page:0')['fields']['page_latest'] = 100008
        result, proof = reference(changed, self.operation)
        self.assertEqual(result['revisionId'], 100008)
        self.assertEqual(result['textId'], 900012)
        self.assertEqual(proof['text'], 'text:0:1')

    def test_real_edge_loss_is_not_hidden_by_relational_keys(self):
        changed = copy.deepcopy(self.fixture)
        changed['edges'] = [e for e in changed['edges'] if not
                            (e['source'] == 'revision:0:2' and e['target'] == 'text:0:2')]
        with self.assertRaisesRegex(relational.OracleAbort, 'missing_text'):
            reference(changed, self.operation)

    def test_namespace_and_for_select(self):
        other = copy.deepcopy(self.operation)
        other['body']['namespace'] = 1
        result, _ = reference(self.fixture, other)
        self.assertEqual(result['pageId'], 1018)
        other['body']['for_select'] = True
        self.assertIsNone(reference(self.fixture, other)[0])
        other['body']['title'] = 'Missing page'
        with self.assertRaisesRegex(relational.OracleAbort, 'invalid_page'):
            graph_reference(self.fixture, other['body'])

    def test_business_prefix_exact_and_manifest_binding(self):
        suite = Path(__file__).resolve().parent
        source = suite / 'app/server.jac'
        provenance = json.loads((suite / 'provenance/source-import-v1.json').read_text())
        expected = provenance['copies'][0]['original']['sha256']
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), expected)
        with tempfile.TemporaryDirectory() as name:
            prepared = prepare_case('wikipedia', 'history64', 42, name)
            actual = (Path(name) / 'server.jac').read_bytes()
            self.assertTrue(actual.startswith(source.read_bytes()))
            self.assertEqual(prepared['operations'], operations())
            self.assertEqual(prepared['fixture_metadata']['validated']['nodes'], 775)

    def test_seed_only_permutes_storage_order(self):
        other = make_fixture(seed=43)
        self.assertNotEqual(self.fixture['nodes'], other['nodes'])
        self.assertEqual(reference(self.fixture, self.operation)[0], reference(other, self.operation)[0])
        self.assertEqual(reference(self.fixture, self.operation)[1]['graph_path'],
                         reference(other, self.operation)[1]['graph_path'])

    def test_physical_state_rejects_extra_edge(self):
        actor = 'a' * 32
        actual = dict(nodes={n['id']: dict(type=n['type'], fields=n['fields']) for n in self.fixture['nodes']},
                      actor=actor, root_ids=[actor],
                      physical_nodes=[dict(key=n['id'], type=n['type'], owner=actor) for n in self.fixture['nodes']],
                      edges=[dict(e, owner=actor, undirected=False) for e in self.fixture['edges']])
        actual['edges'] += [dict(source='@actor', type='GenericEdge', target=n['id'], owner=actor,
                                 undirected=False) for n in self.fixture['nodes']]
        class Client:
            def walker(self, *args, **kwargs): return actual
            def one_report(self, value): return value
        context = dict(root=actor, mapping={})
        self.assertTrue(verify(Client(), context, 'pure', self.fixture)['passed'])
        actual['edges'].append(dict(source='@actor', target='page:0', type='GenericEdge',
                                    owner=actor, undirected=False))
        with self.assertRaisesRegex(AssertionError, 'topology'):
            verify(Client(), context, 'pure', self.fixture)


if __name__ == '__main__':
    unittest.main()
