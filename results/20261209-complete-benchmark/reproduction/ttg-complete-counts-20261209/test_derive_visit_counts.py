import hashlib
import tempfile
import unittest
from pathlib import Path
from derive_visit_counts import derive


class Counts(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'server.jac';self.path.write_text('source')
        self.member=dict(source_file=str(self.path),source_sha256=hashlib.sha256(b'source').hexdigest(),
                         line=10,column=4,ability='walk',member_id='0')
        self.block=dict(block_id='b',kind='output_tree')
        self.catalog=dict(walkers=[dict(walker_role='business_entry',blocks=[dict(
            descriptor=self.block,member_source_map=[self.member])])])
    def access(self,n=0,origin='o'):
        return dict(kind='native_access',workflow_id='w',operation_id='op',access_id=str(n),
            status='returned',source_file=str(self.path),source_line=10,source_column=4,
            function='W.walk',native_query_origins=[origin])
    def snap(self,origins=('o',),op='op'):
        return dict(kind='sql_block_snapshot',workflow_id='w',operation_id=op,snapshot_status='captured',
            snapshot=dict(truncated=False,instances=[dict(instance_id='i',block_id='b',activations=[
                dict(origin=o,member_ids=['0']) for o in origins])]))
    def result(self,events):return derive(dict(events=events),self.catalog,'w')
    def test_tree_multiple_origins_one_dynamic_instance(self):
        r=self.result([self.access(0,'a'),self.access(1,'b'),self.snap(('a','b'))])
        self.assertEqual(r['dynamic_effective_sqlblocks'],1)
        self.assertEqual(r['native_accesses'],2)
    def test_conditional_singleton_counts_each_execution(self):
        self.block['kind']='finite'
        r=self.result([self.access(i) for i in range(3)])
        self.assertEqual(r['dynamic_effective_sqlblocks'],3)
    def test_off_binding_absence_unknown(self):
        self.assertIsNone(self.result([self.access()])['dynamic_effective_sqlblocks'])
    def test_wrong_operation_or_origin_does_not_join(self):
        for snap in (self.snap(('other',)),self.snap(op='other')):
            self.assertIsNone(self.result([self.access(),snap])['dynamic_effective_sqlblocks'])
    def test_unproven_read_is_explicit_singleton(self):
        a=self.access();a['source_line']=20
        self.assertEqual(self.result([a])['dynamic_effective_sqlblocks'],1)
    def test_region_submission_is_separate(self):
        job=dict(kind='visit_job_submitted',workflow_id='w',job=dict(sql_region_id='r',sql_region_instance_id='ri'))
        r=self.result([self.access(),self.snap(),job])
        self.assertEqual(r['actual_submitted_sqlregions'],1)
        self.assertEqual(r['dynamic_effective_sqlblocks'],1)
    def test_all_three_modes_enter_actual_observer_scope(self):
        import os
        from observer import CountObserver
        observer=CountObserver(None,None)
        for mode in ('off','base','adaptive'):
            identity=dict(case_id='c',app='a',scale='larger',repeat_id='r',process_id=os.getpid(),
                workflow_id=mode,operation_id='op',policy_mode=mode,fixture_sha256='x',
                input_fingerprint='y',business_source_roots=[self.temp.name])
            with observer.workflow_scope(identity):
                self.assertEqual(observer._context.get()['policy_mode'],mode)
        self.assertEqual(set(observer._scope_completed),{'off','base','adaptive'})

if __name__=='__main__':unittest.main()
