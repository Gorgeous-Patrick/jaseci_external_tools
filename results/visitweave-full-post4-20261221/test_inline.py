import sys, unittest
from pathlib import Path
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'visitweave-large-db-utilization-20261216'))
from inline_demands import bindings,InlineObserver
class Inline(unittest.TestCase):
    def setUp(self):
        self.j={'tree':{'kind':'output_tree'},'actor':'a','tree_shape':'geometry'}
        o=uuid4()
        self.n=('pairs',1,'q',(('origin',(str(o),)),))
        self.k=('ttg_compiled_pairs_v1',(o,),'geometry','a')
        self.v=(((uuid4(),uuid4()),),())
    def test_exact(self):
        self.assertEqual(bindings(self.j,[(self.n,self.v),(self.k,self.v)]),[(self.k,self.v,self.n)])
    def test_fail(self):
        for a,b in [(self.k[:3]+('b',),self.v),(self.k,(tuple(list(self.v[0])),()))]:
            with self.assertRaises(AssertionError):bindings(self.j,[(self.n,self.v),(a,b)])
    def test_attribution(self):
        o=InlineObserver();o.alias={}
        class Mem: _query_cache={}
        mem=Mem()
        scope=dict(workflow_id='w',process_id='p',phase='evaluation',request_id='r',transaction_id='t',actor='a')
        o.alias[o.validity(scope,mem),o.freeze(self.k),o.token(self.v)]=self.n
        a={'last_key':self.k,'last_value':self.v}
        o._relationship_demand(scope,mem,a,self.v)
        self.assertEqual(o.events[-1]['kind'],'demand')
        self.assertIsNone(o.events[-1]['copy_id'])
        mem._query_cache={}
        o._relationship_demand(scope,mem,a,self.v)
        self.assertEqual(o.events[-1]['kind'],'unknown')
if __name__=='__main__':unittest.main()
