"""Four fixed apps, unchanged business logic, before/after paired runtime study."""
import sys
from copy import deepcopy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'jaseci_external_tools'))
sys.path.insert(0,str(ROOT/'jaseci_external_tools/rw_workflow_suite'))
import fixtures as rw
from deep_visit_suite.fixtures import make_fixture
from deep_visit_suite.catalog import operations
from deep_visit_suite.oracle import reference
APPS=('jdrive','jdrive_rw','openfga_rw','watershed_larger')
def specification(app):
 if app in ('jdrive_rw','openfga_rw'):
  s=rw.specification(app);s['source']=str(ROOT/'jaseci_external_tools/rw_workflow_suite'/app/'app/server.jac');s['operations']=[dict(body=s['arguments'])];return s
 if app=='jdrive':
  s=rw.specification('jdrive_rw');s.update(app=app,field=None,walker='VisibleFolderTree',operations=[dict(body={})],source=str(ROOT/'jaseci_external_tools/rw_workflow_suite/jdrive_rw/app/server.jac'));return s
 if app=='watershed_larger':
  f=make_fixture('watershed_reaches','larger',42)
  f=deepcopy(f);f['edges'].append(dict(source='@actor',target=f['entry'],type='GenericEdge'))
  return dict(app=app,fixture=f,start_key='@actor',field=None,walker='FlowAudit',node_types=['Reach'],edge_types=['Feeds','GenericEdge'],operations=operations('watershed_reaches'),source=str(ROOT/'jaseci_external_tools/deep_visit_suite/apps/watershed_reaches/server.jac'))
 raise ValueError(app)
def expected(spec,mapping,op):
 if spec['app'] in ('jdrive_rw','openfga_rw'):return rw.expected(spec,mapping)
 if spec['app']=='jdrive':return rw.JDRIVE.jdrive_expected(spec['fixture'],mapping)['reports'][0]['entries']
 f=deepcopy(spec['fixture']);f['edges']=[e for e in f['edges'] if e['source']!='@actor'];return reference(f,op)
def actual(spec,walker):
 if spec['app'] in ('jdrive_rw','openfga_rw'):return walker.result
 if spec['app']=='jdrive':return [dict(id=r.id,name=r.name,depth=r.depth,path=r.path) for r in walker.entries]
 return dict(trace=walker.trace,visited=len(walker.trace),max_depth=walker.max_depth,metrics=dict(flow_total=walker.flow_total,high_flow_count=walker.high_flow_count))
def expected_nodes(spec,after):
 if spec['field']:return rw.expected_nodes(spec,after=after)
 return {n['id']:dict(type=n['type'],fields=n['fields']) for n in spec['fixture']['nodes']}
