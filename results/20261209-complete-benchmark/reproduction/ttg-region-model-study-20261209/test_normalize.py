import unittest
from normalize import normalize

class Joins(unittest.TestCase):
 def data(self, samples=16, censored=False):
  return dict(pid=5,integrity=dict(passed=True),events=[
   dict(kind='estimate',sequence=2,request_id='r',role='foreground',model=1,key='k',mean=.25,samples=samples,min_samples=16,revision_start=5,revision_end=5),
   dict(kind='native_labels',sequence=10,request_id='r',role='foreground',model=1,trace=4,family='recursive_call',target='activation',finish_begin=9,result=dict(censored=censored),rows=[dict(row=0,sequence=1,origin='root',values={'k':1}),dict(row=1,sequence=3,origin='child',values={'k':0})])])
 def run_rows(self,d):return normalize(d,{'r':dict(phase='evaluation',operation='read')},'sha:test','app','larger')
 def test_known_root_excluded_future_scored(self):
  r=self.run_rows(self.data());self.assertIsNone(r[0]['prediction']);self.assertEqual(r[1]['prediction'],.25);self.assertEqual(r[1]['actual'],0)
 def test_cold_not_zero(self):
  r=self.run_rows(self.data(samples=15));self.assertIsNone(r[1]['prediction']);self.assertEqual(r[1]['actual'],0)
 def test_censor_not_zero(self):
  r=self.run_rows(self.data(censored=True));self.assertIsNone(r[1]['actual']);self.assertEqual(r[1]['prediction'],.25)
 def test_revision_ambiguous(self):
  d=self.data();d['events'][0]['revision_end']=6;self.assertIsNone(self.run_rows(d)[1]['prediction'])
 def test_no_cross_request_join(self):
  d=self.data();d['events'][0]['request_id']='other';self.assertIsNone(self.run_rows(d)[1]['prediction'])
 def test_unknown_key_no_join(self):
  d=self.data();d['events'][0]['key']='other';self.assertIsNone(self.run_rows(d)[1]['prediction'])
 def test_bad_integrity_rejected(self):
  d=self.data();d['integrity']['passed']=False
  with self.assertRaises(AssertionError):self.run_rows(d)
 def test_nonbinary_counts_preserved(self):
  d=self.data();d['events'][0]['mean']=2.5;d['events'][1]['rows'][1]['values']['k']=3
  r=self.run_rows(d)[1];self.assertEqual((r['prediction'],r['actual'],r['kind']),(2.5,3,'count'))
if __name__=='__main__':unittest.main()
