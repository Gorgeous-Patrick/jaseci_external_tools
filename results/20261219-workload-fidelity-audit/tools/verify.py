"""Cross-check final deliverables and replay the denominators. Run without -O."""
import json,csv,hashlib,statistics,re
from paths import E,A,binds,W
def rows(name):
 with (A/name).open() as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
docs=['REPORT-zh.md','FINDINGS.md','SOURCE_MAP.md','PAPER-TEXT.md','CHECKLIST.md','FIDELITY_MATRIX.csv']
report=(A/docs[0]).read_text()
for name in docs[:-1]:
 text=(A/name).read_text()
 for link in re.findall(r'\]\(([^)]+)\)',text):
  if not link.startswith('https://'):assert (A/link).exists(),link
 prev=0
 for line in text.splitlines():
  n=line.count('|') if line.startswith('|') else 0
  if prev and n:assert n==prev,line
  prev=n
items=rows(docs[-1])
assert len(items)==len({r['id'] for r in items})==94
assert len(set(x['application'] for x in items))==8
for x in items:
 assert x['id']+' '+x['upstream_logic'] in report
 assert all(x.values()) and len([k for k in x if k[0].isdigit()])==19
 assert len(x['upstream_commit'])==len(x['jac_business_commit'])==40
 assert x['upstream_commit'] in (A/'SOURCE_MAP.md').read_text()
 assert x['jac_business_commit'] in (A/'SOURCE_MAP.md').read_text()
for x in rows('evidence/source-files.csv'):
 assert x['github_tree_match']=='True' and sha(A/x['local'])==x['sha256']
for x in rows('evidence/local-files.csv'):assert sha(W/x['workspace_path'])==x['sha256']
parts=(A/docs[3]).read_text().split('## ')
words=[len(x.split('\n',1)[1].strip().split()) for x in (parts[1],parts[3])]
assert 100<=words[0]<=150 and 80<=words[1]<=120
records=rows('evidence/off-protocol-by-operation.csv')
assert len(records)==29 and all(int(x['occurrences'])==24 for x in records)
ops=rows('evidence/operation-means.csv')
for k,b in binds.items():
 assert len([r for r in ops if r['app']==b['app']])==4*len([i for i in records if i['code']==k])
 if k in ['CT','T3']:
  seq={m:{r['operation']:float(r['mean_ms']) for r in ops if r['app']==b['app'] and r['mode']==m} for m in ('off','adaptive','adaptive-one')}
  broad={'T3':'expand_all','CT':'public_menu'}[k]
  for m,d in seq.items():
   for val in (d[broad],sum(d.values())-d[broad]):
    assert ('%.2f'%val) in report,(k,m,val)
  assert all(seq['adaptive'][o]>v for o,v in seq['off'].items() if o!=broad)
for r in rows('evidence/e2e.csv'):
 v=[float(z['e2e_ms']) for z in rows('evidence/e2e-process.csv') if z['app']==r['app'] and z['arm']==r['arm']]
 assert len(v)==3 and abs(statistics.mean(v)-float(r['e2e_ms']))<1e-6
 assert min(v)==float(r['min_ms']) and max(v)==float(r['max_ms'])
proof=dict(passed=True,apps=len(binds),mappings=len(items),off_eval_requests=sum(int(x['occurrences']) for x in records),source_files=len(rows('evidence/source-files.csv')),english_words=words,deliverables={p:sha(A/p) for p in docs})
(E/'verification.json').write_text(json.dumps(proof,indent=2)+'\n')
print(proof)
