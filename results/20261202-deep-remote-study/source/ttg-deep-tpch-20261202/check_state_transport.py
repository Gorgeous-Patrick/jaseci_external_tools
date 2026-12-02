"""Replay actual successful native state through the new reference transport; no DB."""
import hashlib,json,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'jaseci_external_tools'))
from deep_visit_tpch.adapter import read_evidence,fixture_state
source=ROOT/'project-notes/measurements/ttg-deep-remote-20261202/smoke-q17-sf001-v1/summary.json'
original=json.loads(source.read_text())
assert original['passed']
observed=original['prestate']
assert observed['state']==fixture_state('sf001')
checks=[]
with tempfile.TemporaryDirectory(prefix='ttg-tpch-transport-')as directory:
 store=Path(directory)
 for key in ('state','identities'):
  raw=json.dumps(observed[key],sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
  sha=hashlib.sha256(raw).hexdigest();p=store/(key+'-'+sha+'.json');p.write_bytes(raw)
  ref=dict(path=str(p),sha256=sha)
  assert read_evidence(ref,store)==observed[key];checks.append(key+' exact actual-native roundtrip')
  try:read_evidence(dict(ref,sha256='0'*64),store)
  except AssertionError:checks.append(key+' corrupt-hash rejection')
  else:raise AssertionError('Corrupt hash accepted')
  try:read_evidence(ref,store/'another-owned-store')
  except AssertionError:checks.append(key+' escaped-path rejection')
  else:raise AssertionError('Escaped path accepted')
 assert set(observed['identities'])=={n['id']for n in observed['state']['nodes']}
 checks.append('full actual identity coverage')
result=dict(passed=True,checks=checks,source_smoke=dict(path=str(source),sha256=hashlib.sha256(source.read_bytes()).hexdigest()),
            nodes=observed['domain_nodes'],edges=observed['domain_edges'],DB_calls=0,
            scope='Recorded successful native state through reference transport; new native execution still pending',
            source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
out=ROOT/'project-notes/measurements/ttg-deep-tpch-20261202/state-transport-check-v1.json'
with out.open('x')as f:json.dump(result,f,indent=2);f.write('\n')
print(json.dumps(result))
