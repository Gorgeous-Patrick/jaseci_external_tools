"""Execute actual business.js with fixture-derived model mocks, no DB/Jac imports.
--business supports the original-tool generated business for the same oracle checks.
"""
import argparse, hashlib, importlib.util, json, math, subprocess
from pathlib import Path
from uuid import UUID, uuid5
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
APP='openfga_check'
SRC=ROOT/'jaseci_external_tools/conditional_business_suite'/APP
MODEL_CONFIG={'PermissionObject': ['PermissionObject', None], 'GrantForObject': ['DirectGrant', 'HasGrant'], 'TupleForObject': ['UsersetTuple', 'HasUserset'], 'TargetForTuple': ['PermissionObject', 'TupleTarget']}
DRIVER=r"""
const vm=require('vm'), fs=require('fs'), assert=require('assert');
const data=JSON.parse(fs.readFileSync(0,'utf8')), calls=[];
const nodes=new Map(data.fixture.nodes.map(n=>[n.id,n]));
const byUUID=new Map(Object.entries(data.mapping).map(([k,v])=>[v,k]));
const actor=data.actor;
const models={};
for(const [name, config] of Object.entries(data.models)) {
  const [nodeType,edgeType]=config;
  const records=[];
  if(edgeType===null) {
    for(const n of data.fixture.nodes) if(n.type===nodeType)
      records.push({id:data.mapping[n.id],owner_id:actor,...n.fields});
  } else {
    data.fixture.edges.forEach((e,seq)=>{
      if(e.type!==edgeType)return;
      const n=nodes.get(e.target);
      assert.strictEqual(n.type,nodeType);
      records.push({id:data.mapping[n.id],owner_id:actor,parent_id:data.mapping[e.source],
        edge_id:String(seq).padStart(10,'0'),seq,...n.fields});
    });
  }
  function find(options) {
    assert.strictEqual(options.where.owner_id,actor);
    let found=records.filter(row=>Object.entries(options.where).every(([k,v])=>Array.isArray(v)?v.includes(row[k]):row[k]===v));
    if(options.order) found.sort((a,b)=>{
      for(const [key,direction] of options.order) {
        assert.strictEqual(direction,'ASC');
        if(a[key]<b[key])return -1;if(a[key]>b[key])return 1;
      }return 0;
    });
    calls.push({model:name,where:options.where,n:found.length});
    return found.map(x=>({...x}));
  }
  models[name]={findAll:async options=>find(options),findOne:async options=>find(options)[0]??null};
}
const mod={exports:{}};
vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{
 module:mod,Map,Set,Number,
 require:name=>{if(name==='./models')return models;if(name==='sequelize')return {};throw new Error(name);}
});
mod.exports.workflow(actor,data.input).then(result=>process.stdout.write(JSON.stringify({result,calls})))
 .catch(e=>process.stdout.write(JSON.stringify({error:e.message,calls})));
"""
def load(name):
 spec=importlib.util.spec_from_file_location(APP+'_'+name,SRC/(name+'.py'))
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

def run(business):
 fixtures,oracle=load('fixtures'),load('oracle');rows=[]
 for scale in ('small','moderate','larger'):
  fixture=fixtures.make_fixture(scale,42);oracle.validate_fixture(fixture)
  mapping={n['id']:str(uuid5(UUID(int=1),n['id'])) for n in fixture['nodes']}
  actor=str(UUID(int=2))
  for op in fixtures.operations():
   body=dict(op['body'],target_id=mapping[op['target_key']])
   payload=dict(fixture=fixture,mapping=mapping,models=MODEL_CONFIG,input=body,actor=actor)
   p=subprocess.run(['node','-e',DRIVER,str(business)],input=json.dumps(payload),text=True,capture_output=True,check=True)
   actual=json.loads(p.stdout);assert 'error' not in actual,actual
   expected=oracle.reference(fixture,op)
   assert set(actual['result'])==set(expected)
   for key,value in expected.items():
    if isinstance(value,float):assert math.isclose(actual['result'][key],value,rel_tol=1e-12,abs_tol=1e-9),(actual,expected)
    else: assert actual['result'][key]==value,(actual,expected)
   # Every relationship query is cached within the request, including tuple targets.
   for model in ['GrantForObject', 'TupleForObject', 'TargetForTuple']:
    keys=[r['where']['parent_id'] for r in actual['calls'] if r['model']==model]
    assert len(keys)==len(set(keys)),(model,'application cache lost')
   rows.append(dict(scale=scale,operation=op['op_id'],passed=True,query_calls=len(actual['calls']),
      per_model={name:sum(r['model']==name for r in actual['calls']) for name in MODEL_CONFIG},
      query_trace_sha256=hashlib.sha256(json.dumps(actual['calls'],sort_keys=True).encode()).hexdigest()))
 # Depth boundary is checked before grant lookup; no optimized successful answer can bypass it.
 if APP=='openfga_check':
  op=fixtures.operations()[0];payload['input']=dict(op['body'],max_depth=0,target_id=mapping[op['target_key']])
  p=subprocess.run(['node','-e',DRIVER,str(business)],input=json.dumps(payload),text=True,capture_output=True,check=True)
  actual=json.loads(p.stdout);assert actual['error']=='Resolution depth exceeded' and len(actual['calls'])==1
  rows.append(dict(case='depth-zero',passed=True))
 return dict(passed=True,business=dict(path=str(business),sha256=hashlib.sha256(business.read_bytes()).hexdigest()),
   fixture=hashlib.sha256((SRC/'fixtures.py').read_bytes()).hexdigest(),oracle=hashlib.sha256((SRC/'oracle.py').read_bytes()).hexdigest(),
   scope='Pure fixture models/oracle; no Sequelize SQL, DB, native or performance claim',checks=rows)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--business',type=Path,default=HERE/'business.js');p.add_argument('--receipt',type=Path)
 args=p.parse_args();result=run(args.business.resolve())
 if args.receipt:
  with args.receipt.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
 print(json.dumps(result))
