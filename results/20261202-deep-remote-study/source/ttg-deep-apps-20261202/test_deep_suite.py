"""DB/runtime-free fixture, exact-reference and runner-interface checks."""
from copy import deepcopy
from pathlib import Path
from dataclasses import dataclass
import importlib.util
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import UUID

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'jaseci_external_tools'))
from deep_visit_suite import catalog,make_fixture,operations,reference,depth_evidence,validate_fixture,adapter
from deep_visit_suite.oracle import START_FLAGS


class SuiteChecks(unittest.TestCase):
    def test_all_twenty_scale_fixtures_are_deterministic_deep_and_pruned(self):
        self.assertEqual(len(catalog()),10)
        for row in catalog():
            for scale in ('moderate','larger'):
                with self.subTest(app=row['app'],scale=scale):
                    f=make_fixture(row['app'],scale)
                    self.assertEqual(f,make_fixture(row['app'],scale))
                    e=validate_fixture(f)
                    self.assertGreaterEqual(e['max_traversed_depth'],5)
                    self.assertGreater(e['pruned_nodes'],0)
                    self.assertEqual(len(e['witness_path']),e['max_traversed_depth'])
                    self.assertEqual(len(set(e['witness_path'])),len(e['witness_path']))
                    for op in operations(row['app']):
                        r=reference(f,op);self.assertEqual(r['visited'],len(r['trace']))
                        self.assertEqual(e['max_traversed_depth'],depth_evidence(f,r)['max_traversed_depth'])

    def test_empty_root_admission_control_all_apps(self):
        for row in catalog():
            f=make_fixture(row['app'],'moderate');root=f['nodes'][0]
            root['fields'][START_FLAGS[row['app']]]=False
            for op in operations(row['app']):
                r=reference(f,op)
                self.assertEqual(r['trace'],[]);self.assertEqual(r['max_depth'],0)
                self.assertTrue(all(value==0 for value in r['metrics'].values()))

    def test_repeated_business_values_are_distinct_visits(self):
        f=dict(app='watershed_reaches',entry='a',nodes=[
            dict(id='a',type='Reach',fields=dict(key='a',level=1,flow=2,open=True)),
            dict(id='b',type='Reach',fields=dict(key='b',level=2,flow=5,open=True)),
            dict(id='c',type='Reach',fields=dict(key='c',level=2,flow=5,open=True)),
            dict(id='d',type='Reach',fields=dict(key='d',level=3,flow=99,open=False)),
            dict(id='e',type='Reach',fields=dict(key='e',level=4,flow=100,open=True))],edges=[
            dict(source='a',target='b',type='Feeds'),dict(source='a',target='c',type='Feeds'),
            dict(source='b',target='d',type='Feeds'),dict(source='d',target='e',type='Feeds')])
        r=reference(f,dict(body={'threshold':4}))
        self.assertEqual([t['key']for t in r['trace']],['a','b','c'])
        self.assertEqual(r['metrics'],dict(flow_total=12,high_flow_count=2))

    def test_heterogeneous_chain_returns_type_specific_reductions(self):
        f=dict(app='assembly_bom',entry='p',nodes=[
            dict(id='p',type='Part',fields=dict(key='p',level=1,overhead=7,released=True)),
            dict(id='q',type='Part',fields=dict(key='q',level=2,overhead=3,released=True)),
            dict(id='m',type='Material',fields=dict(key='m',level=3,mass=11,available=True))],edges=[
            dict(source='p',target='q',type='Subassembly'),dict(source='q',target='m',type='Consumes')])
        r=reference(f,dict(body={'threshold':10}))
        self.assertEqual(r['metrics'],dict(assembly_overhead=10,material_mass=11,heavy_materials=1))
        self.assertEqual([x['handler']for x in r['trace']],['part','part','material'])

    def test_depth_check_rejects_reordered_or_truncated_actual_trace(self):
        f=make_fixture('supply_provenance','moderate');r=reference(f,operations(f['app'])[0])
        bad=deepcopy(r);bad['trace']=bad['trace'][:-1]
        with self.assertRaises(AssertionError):depth_evidence(f,bad)
        bad=deepcopy(r);bad['trace'][1:3]=reversed(bad['trace'][1:3])
        with self.assertRaises(AssertionError):depth_evidence(f,bad)

    def test_fixed_graph_validator_rejects_shared_duplicate_targets(self):
        f=make_fixture('watershed_reaches','moderate');f['edges'].append(dict(f['edges'][0]))
        with self.assertRaises(AssertionError):validate_fixture(f)

    def test_runner_binding_files_and_actual_full_state_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            a=adapter('clinical_rounds','moderate',42)
            prepared=a.prepare_case('clinical_rounds','moderate',42,Path(temp)/'case')
            self.assertTrue((Path(prepared['source_dir'])/'server.jac').exists())
            expected_nodes={n['id']:{'type':n['type'],'fields':n['fields']}for n in a.fixture['nodes']}
            actor='primaryactor'
            state=dict(nodes=expected_nodes,edges=[dict(e,undirected=False,owner=actor)for e in a.fixture['edges']]+[
                dict(source='@actor',target=a.fixture['entry'],type='GenericEdge',undirected=False,owner=actor)],
                actor=actor,root_ids=[actor],physical_nodes=[dict(key=n['id'],type=n['type'],owner=actor)for n in a.fixture['nodes']])
            class Client:
                token='ephemeral'
                def walker(self,name,body):return {'data':{'reports':[state]}}
                def one_report(self,envelope):
                    reports=envelope['data']['reports'];assert len(reports)==1;return reports[0]
            c=Client();ctx={'mapping':{'known':'uid'},'root':actor}
            self.assertTrue(a.verify(c,ctx,'restart')['passed'])
            original=deepcopy(state)
            # Missing root attachment, unexpected root link, changed direction,
            # foreign node/edge owner and an unlisted stored node must all fail.
            state['edges']=state['edges'][:-1]
            with self.assertRaises(AssertionError):a.verify(c,ctx,'restart')
            state.clear();state.update(deepcopy(original));state['edges'].append(dict(state['edges'][-1],target=a.fixture['nodes'][1]['id']))
            with self.assertRaises(AssertionError):a.verify(c,ctx,'restart')
            state.clear();state.update(deepcopy(original));state['edges'][0]['undirected']=True
            with self.assertRaises(AssertionError):a.verify(c,ctx,'restart')
            state.clear();state.update(deepcopy(original));state['edges'][0]['owner']='foreign'
            with self.assertRaises(AssertionError):a.verify(c,ctx,'restart')
            state.clear();state.update(deepcopy(original));state['physical_nodes'][0]['owner']='foreign'
            with self.assertRaises(AssertionError):a.verify(c,ctx,'restart')
            state.clear();state.update(deepcopy(original));state['physical_nodes'].append(dict(key='@unmapped:extra',type='Room',owner=actor))
            with self.assertRaises(AssertionError):a.verify(c,ctx,'restart')

    def test_inspector_preserves_root_links_owners_direction_and_unmapped_records(self):
        actor=UUID(int=1);node=UUID(int=2);extra=UUID(int=3);queries=[]
        @dataclass
        class Reach:
            key:str='reach:0'
            level:int=1
            flow:int=5
            open:bool=True
        def rows(sql,params):
            queries.append(sql)
            if "kind = 'NodeAnchor'"in sql:
                return [(str(actor),'Root',None),(str(node),'Reach',str(actor)),(str(extra),'Reach',str(actor))]
            return [(str(actor),'GenericEdge',str(node),False,str(actor)),
                    (str(actor),'GenericEdge',str(extra),True,None)]
        context=SimpleNamespace(user_root=SimpleNamespace(id=actor),mem=SimpleNamespace(store=SimpleNamespace(rows=rows)))
        fake=SimpleNamespace(get_object=lambda uid:Reach(),get_context=lambda:context)
        p=ROOT/'jaseci_external_tools/deep_visit_suite/native_seed.py'
        spec=importlib.util.spec_from_file_location('deep_inspector_test_only',p)
        module=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{'jaclang':SimpleNamespace(JacRuntimeInterface=fake)}):
            spec.loader.exec_module(module)
        actual=module.inspect_graph({'reach:0':node.hex})
        self.assertEqual(actual['edges'][0],dict(source='@actor',target='reach:0',type='GenericEdge',undirected=False,owner=actor.hex))
        self.assertEqual(actual['edges'][1]['target'],'@unmapped:'+extra.hex)
        self.assertTrue(actual['edges'][1]['undirected']);self.assertIsNone(actual['edges'][1]['owner'])
        self.assertEqual(actual['physical_nodes'][1]['key'],'@unmapped:'+extra.hex)
        self.assertTrue(any('undirected, root_id::text' in sql for sql in queries))


if __name__=='__main__':unittest.main()
