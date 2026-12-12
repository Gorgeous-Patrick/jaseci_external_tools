"""Existing strict native adapter and JS request mapping; no database on import."""
from pathlib import Path
import sys
from uuid import UUID
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'jaseci_external_tools'))
from conditional_business_suite.openfga_check.prepare import adapter
APP='openfga_check'
def bound_adapter(scale='larger',seed=42): return adapter(APP,scale,seed)
def request_body(operation,context):
 return dict(operation['body'],target_id=str(UUID(context['mapping'][operation['target_key']])))
def compare(envelope,operation,context=None,*,scale='larger',seed=42):
 class Client:
  @staticmethod
  def one_report(value):
   assert set(value)=={'reports'} and len(value['reports'])==1
   return value['reports'][0]
 return bound_adapter(scale,seed).compare(Client,operation,envelope,context)
