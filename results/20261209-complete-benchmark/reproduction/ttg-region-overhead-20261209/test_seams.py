"""Transformation grammar and exact prefix retention, no runtime/DB imports."""
import ast
from pathlib import Path
import unittest
from unittest.mock import patch
import seams
SOURCE=Path(__file__).resolve().parents[2]/'jac-ttg/jac/jaclang/runtime/ttg_access_plan.py'

class Transform(unittest.TestCase):
 def original(self):
  tree=ast.parse(SOURCE.read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='BackgroundSQLRun')
  f=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='enqueue')
  namespace={};exec(compile(ast.fix_missing_locations(ast.Module(body=[f],type_ignores=[])),str(SOURCE),'exec'),namespace)
  return namespace['enqueue']
 def test_real_frozen_method_prefix_and_no_snapshot(self):
  module,binding=seams.transformed_enqueue(self.original());compile(module,'<test-fixed-skip>','exec')
  self.assertEqual(len(binding['production_enqueue_sha256']),64)
  calls=[n for n in ast.walk(module) if isinstance(n,ast.Call)]
  self.assertFalse(any(isinstance(n.func,ast.Name) and n.func.id in ('_background_pool','_background_submit') for n in calls))
  self.assertFalse(any(isinstance(n.func,ast.Attribute) and n.func.attr=='_snapshot' for n in calls))
  self.assertEqual(sum(isinstance(n.func,ast.Attribute) and n.func.attr=='estimate' for n in calls),3)
 def test_wrong_grammar_rejected(self):
  with patch.object(seams.inspect,'getsource',return_value='def enqueue(self):\n return None\n'):
   with self.assertRaises(AssertionError):seams.transformed_enqueue(self.original())
 def test_no_hot_timers_inserted(self):
  module,_=seams.transformed_enqueue(self.original())
  self.assertNotIn('perf_counter',ast.unparse(module))
if __name__=='__main__':unittest.main()
