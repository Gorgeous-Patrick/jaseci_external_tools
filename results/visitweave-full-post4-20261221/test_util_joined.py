import unittest
from uuid import uuid4
import util_joined
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'visitweave-large-db-utilization-20261216'))
from utilization_observer import Observer

class Copies(unittest.TestCase):
    def setUp(self):
        self.uid=str(uuid4())
        self.job=dict(tree={'traversal':'output_tree'},isolation='serializable')
        self.path=(str(uuid4()),self.uid,str(uuid4()))+(None,)*8
        self.raw=self.path+(1,self.uid,'NodeAnchor')+(None,)*10
        self.dup=self.path+(2,)+(None,)*12
        self.q=[(s,{}) for s in ['BEGIN','','','','SELECT pg_backend_pid()','WITH vw_paths AS MATERIALIZED (SELECT p.*,a.id, a.kind, ...)','ROLLBACK','RESET ALL']]
        self.r=[[],[],[],[],[(5,)], [self.raw,self.dup],[],[]]

    def test_duplicate_target(self):
        self.assertEqual(util_joined.inspect_batch(self.job,self.q,self.r),([self.path]*2,{self.uid:0}))

    def test_wrong_uid(self):
        self.r[5][0]=self.raw[:-12]+(str(uuid4()),)+self.raw[-11:]
        with self.assertRaises(ValueError):util_joined.inspect_batch(self.job,self.q,self.r)

    def test_repeat_payload(self):
        self.r[5][1]=self.path+(2,)+self.raw[-12:]
        with self.assertRaises(ValueError):util_joined.inspect_batch(self.job,self.q,self.r)

    def test_copy_reuse(self):
        old=Observer._record_batch,Observer.fetched
        try:
            util_joined.install()
            o=Observer()
            scope=dict(workflow_id='wf',process_id='p',phase='cold')
            state=dict(job=self.job,scope=scope,job_id='j',validity='v')
            o._worker.set(state)
            o._record_batch(state,(self.q,),{},self.r)
            self.assertFalse(o.errors)
            self.assertEqual(o.fetched(scope,'payload',('payload','v',self.uid),
                              job_id='j',batch='load_full',member=self.uid),'1')
            self.assertEqual(len(o.events),1)
            self.assertEqual(o.events[0]['batch'],'combined')
        finally:
            Observer._record_batch,Observer.fetched=old
if __name__=='__main__':unittest.main()
