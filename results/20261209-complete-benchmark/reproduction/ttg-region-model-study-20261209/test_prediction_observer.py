"""Actual pure production model/trace classes, without compiler/DB startup."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
import prediction_observer
ROOT=Path(__file__).resolve().parents[2]/'jac-ttg/jac/jaclang/runtime'

class Observer(unittest.TestCase):
 def setUp(self):
  self.saved={k:v for k,v in sys.modules.items() if k=='jaclang' or k.startswith('jaclang.')}
  for k in self.saved:sys.modules.pop(k)
  for name in ('jaclang','jaclang.runtime'):
   m=types.ModuleType(name);m.__path__=[];sys.modules[name]=m
  self.modules={}
  for short in ('ttg_sqlregion','ttg_call_prediction','ttg_visit_region_runtime'):
   name='jaclang.runtime.'+short;spec=importlib.util.spec_from_file_location(name,ROOT/(short+'.py'));m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m)
   setattr(sys.modules['jaclang.runtime'],short,m);self.modules[short]=m
  self.tmp=tempfile.TemporaryDirectory(prefix='ttg-dec9-prediction-test-')
  self.flush=prediction_observer.install(self.tmp.name,types.SimpleNamespace(binding=lambda:('req','foreground','none')))
 def tearDown(self):
  self.flush();self.tmp.cleanup()
  for k in list(sys.modules):
   if k=='jaclang' or k.startswith('jaclang.'):sys.modules.pop(k)
  sys.modules.update(self.saved)
 def result(self):
  self.flush();return json.loads(next(Path(self.tmp.name).glob('*.json')).read_text())
 def test_real_model_return_and_feedback_once(self):
  M=self.modules['ttg_sqlregion'];m=M.VisitCountModel()
  for _ in range(16):m.observe('k',1)
  estimate=m.estimate('k');self.assertEqual((estimate.mean,estimate.samples),(1,16))
  data=self.result();self.assertTrue(data['integrity']['passed']);e=data['events'];self.assertEqual(len(e),1);self.assertEqual(e[0]['revision_start'],16)
 def test_native_root_before_forecast_child_after(self):
  M=self.modules['ttg_sqlregion'];C=self.modules['ttg_call_prediction'];m=M.VisitCountModel()
  for _ in range(16):m.observe('k',1)
  t=C.NativeCallTrace('k','activation',model=m);t.enter(10);t.reached_read(10);m.estimate('k');t.enter(11,10)
  result=t.finish(True);self.assertEqual(result['trained'],2);self.assertEqual(m.estimate('k').samples,18)
  data=self.result();self.assertTrue(data['integrity']['passed']);rows=[e for e in data['events'] if e['kind']=='native_labels'][0]['rows'];self.assertEqual([r['values']['k'] for r in rows],[1,0])
 def test_failed_scope_not_trained(self):
  C=self.modules['ttg_call_prediction'];M=self.modules['ttg_sqlregion'];m=M.VisitCountModel();t=C.NativeCallTrace('k','continuation',model=m);t.enter(1);t.enter(2,1);t.finish(False)
  self.assertEqual(m.estimate('k').samples,0);data=self.result();self.assertTrue([e for e in data['events'] if e['kind']=='native_labels'][0]['result']['censored'])
 def test_visit_executions_not_successor_insertions(self):
  M=self.modules['ttg_sqlregion'];V=self.modules['ttg_visit_region_runtime'];m=M.VisitCountModel();cert={'source_digest':'abc','visits':[{'rule_id':'0','ability':'walk'}]};t=V.VisitRegionTrace(cert,m,'ctx')
  t.entry('walk');t.inserted(3);t.confirm('0');t.finish(True)
  self.assertEqual(m.estimate(t.key('0')).mean,3);self.assertEqual(m.estimate(t.execution_key('0')).mean,1)
  data=self.result();e=[e for e in data['events'] if e['kind']=='native_labels'][0];self.assertEqual(e['rows'][0]['values'][t.execution_key('0')],1);self.assertEqual(e['rows'][0]['native_insertions']['0'],3)
 def test_second_finish_no_duplicate_labels(self):
  C=self.modules['ttg_call_prediction'];t=C.NativeCallTrace('k','activation');t.enter(1);t.finish(True);t.finish(True)
  self.assertEqual(sum(e['kind']=='native_labels' for e in self.result()['events']),1)
if __name__=='__main__':unittest.main()
