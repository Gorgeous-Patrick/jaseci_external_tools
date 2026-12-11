import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ttg-complete-counts-20261209'))
import count_member_frames as m

class Frames(unittest.TestCase):
 def data(self):
  t=dict(kind='finite',certificate_key='cert',block_id='block',members=[dict(member_id='0',required=True),dict(member_id='1',required=True)])
  d=dict(t,ability='expand');cert=dict(helper_name='expand',rules=[dict(rule_id=0,origin_rule=None),dict(rule_id=1,origin_rule=0)])
  origin='00000000-0000-0000-0000-000000000001'
  aa=[dict(access_id='a'+str(i),operation_id='op',invocation_id='callee',read_site_id='s'+str(i),status='returned',function='W.expand',seq=i+3,native_query_origins=[origin],cache_keys=[dict(key_status='exact',actor_id=None,epoch_id='1')]) for i in range(2)]
  pre=dict(descriptor=d,operation_id='op',origin_id=origin,actor_id=None,epoch_id='1',scope_key='scope',native_event_sequence_before=1,business_frame=dict(invocation_id='caller'))
  post=dict(status='declined');events=[dict(pre=pre,post=post,attempt_seq=1)]
  pp=[dict(read_site_id='s'+str(i),member_id=str(i),template_key='key') for i in range(2)]
  return [aa,events,{'key':t},{'key':d},{'cert':cert},pp,'wf']
 def test_caller_callee_distinct(self):
  d=self.data();r=m.finite_frame_groups(*d);self.assertEqual(len(r['groups']),1);self.assertFalse(r['unknowns'])
 def test_epoch_mismatch_unknown(self):
  d=self.data();d[1][0]['pre']['epoch_id']='2';r=m.finite_frame_groups(*d);self.assertEqual(len(r['groups']),0);self.assertEqual(len(r['unknowns']),2)
 def test_two_roots_not_silently_merged(self):
  d=self.data();a=copy.deepcopy(d[0][0]);a.update(access_id='second',seq=8);d[0].append(a);r=m.finite_frame_groups(*d);self.assertFalse(r['groups']);self.assertEqual(len(r['unknowns']),3)
 def test_same_origin_two_invocations_count_twice(self):
  d=self.data();aa=copy.deepcopy(d[0]);
  for a in aa:a.update(access_id=a['access_id']+'later',invocation_id='callee2',seq=a['seq']+10)
  d[0]+=aa;r=m.finite_frame_groups(*d);self.assertEqual(len(r['groups']),2);self.assertEqual(len({g['dynamic_sqlblock_id'] for g in r['groups']}),2)
 def test_conditional_member_rejected(self):
  d=self.data();d[4]['cert']['rules'][1]['conditional_transition']=True
  with self.assertRaises(AssertionError):m.finite_frame_groups(*d)
if __name__=='__main__':unittest.main()
