"""Native callee-frame finite groups and already-proved tree activations.

No heuristic caller/callee frame equality: a unique native root read anchors
one actual invocation, and the compiler certifies dependent member origins.
"""
from collections import defaultdict,Counter
import hashlib,json
import analyze_bind_entries as old
import member_proofs as mapper
import derive_visit_counts as visits

def inventory(raw,catalog,catalog_ref,source_ref,accesses):
 templates={};descs={};certs={}
 for w in catalog['walkers']:
  if w.get('walker_role')!='business_entry':continue
  certs.update({c['source_digest']:c for c in w.get('recursive_calls',{}).values()})
  for b in w['blocks']:
   d=b['descriptor'];k=mapper.runtime_stats_key(d);descs[k]=d
   templates[k]=dict(template_key=k,stats_key=k,block_id=d['block_id'],kind=d['kind'],certificate_key=d.get('certificate_key'),source_key=d['source_key'],members=d['members'])
 inv=dict(templates=list(templates.values()),truncated=False,dropped_bindings=0,dropped_entries=0)
 proofs=mapper.build_member_proofs(catalog,[inv],accesses,source_ref=source_ref,catalog_ref=catalog_ref)
 assert proofs['member_map_complete']
 return templates,descs,certs,proofs['member_proofs']

def finite_frame_groups(accesses,attempts,templates,descs,certs,proofs,workflow_id):
 bysite=defaultdict(list)
 for p in proofs:bysite[p['read_site_id']].append(p)
 buckets=defaultdict(list);unknown=[]
 for a in accesses:
  matches=bysite.get(a.get('read_site_id'),[])
  if len(matches)!=1 or not a.get('invocation_id'):
   unknown.append(dict(access_id=a['access_id'],reason='no_unique_member_or_invocation'));continue
  p=matches[0];buckets[(a['operation_id'],a['invocation_id'],p['template_key'])].append((a,p))
 groups=[];covered=set()
 for (operation,frame,key),values in buckets.items():
  t=templates[key];desc=descs[key];cert=certs[t['certificate_key']]
  assert t['kind']=='finite' and all(m['required'] for m in t['members'])
  rules={str(r['rule_id']):r for r in cert['rules']}
  assert set(rules)=={m['member_id'] for m in t['members']}
  roots=[k for k,r in rules.items() if r.get('origin_rule') is None]
  assert len(roots)==1 and all(not r.get('conditional_transition') for r in rules.values())
  assert all(str(r['origin_rule']) in rules for r in rules.values() if r.get('origin_rule') is not None)
  rootrows=[a for a,p in values if p['member_id']==roots[0]]
  if len(rootrows)!=1:
   unknown.extend(dict(access_id=a['access_id'],reason='root_execution_not_unique') for a,p in values);continue
  root=rootrows[0];origin=root.get('native_query_origins');keys=[k for k in root.get('cache_keys',[]) if k.get('key_status')=='exact']
  assert all(a['status']=='returned' and a['function'].rsplit('.',1)[-1]==cert['helper_name'] for a,p in values)
  assert all(a['seq']>=root['seq'] for a,p in values)
  if not origin or len(origin)!=1 or len(keys)!=1:
   unknown.extend(dict(access_id=a['access_id'],reason='root_origin_or_epoch_unproven') for a,p in values);continue
  k=keys[0];matches={}
  for e in attempts:
   pre=e['pre'];post=e['post']
   if pre.get('descriptor')!=desc or pre['operation_id']!=operation or pre['origin_id']!=origin[0] or pre['actor_id']!=k['actor_id'] or str(pre['epoch_id'])!=str(k['epoch_id']) or pre['native_event_sequence_before']>=root['seq']:continue
   cid=old.candidate_id(key,pre['scope_key'],pre['epoch_id'],pre['actor_id'],pre['origin_id'],'finite')
   assert post['status'] in ('accepted_binding','declined')
   if post['status']=='accepted_binding':
    assert post['returned_instance_id']==cid and post['template_key']==key
    assert all(post[f]==pre[f] for f in ('origin_id','actor_id','epoch_id','scope_key'))
   matches.setdefault(cid,[]).append(e)
  if len(matches)!=1:
   unknown.extend(dict(access_id=a['access_id'],reason='root_bind_scope_unproven') for a,p in values);continue
  cid,ev=next(iter(matches.items()));gid=hashlib.sha256(json.dumps([workflow_id,frame,root['access_id'],key]).encode()).hexdigest()
  g=dict(dynamic_sqlblock_id=gid,template_key=key,block_id=t['block_id'],kind='finite',native_access_ids=[a['access_id'] for a,p in values],origin_ids=sorted({o for a,p in values for o in a.get('native_query_origins',[])}),member_ids=sorted({p['member_id'] for a,p in values}),evidence_method='runtime_observed_native_demand',entry_identity_evidence='native_callee_invocation_root_plus_compiled_origin_dependencies',actual_binding=any(e['post']['status']=='accepted_binding' for e in ev),root_binding_candidate=cid,root_access_id=root['access_id'],invocation_id=frame,operation_id=operation,binding_attempt_seqs=[e['attempt_seq'] for e in ev])
  groups.append(g);covered.update(g['native_access_ids'])
 return dict(groups=groups,uncovered_access_ids=sorted({a['access_id'] for a in accesses}-covered),unknowns=unknown,entry_identity_counts=dict(Counter(g['entry_identity_evidence'] for g in groups)))

def derive(raw,catalog,*,catalog_ref,source_ref,workflow_id):
 bind=raw['sql_block_bind_attempts'];assert raw['bind_attempt_capture_passed'] and raw['dropped']==0
 assert bind['complete'] and bind['capture_errors']==bind['dropped_attempts']==0 and bind['total_attempts']==bind['recorded_attempts']==len(bind['events'])
 accesses=[e for e in raw['events'] if e['kind']=='native_access' and e.get('workflow_id')==workflow_id]
 templates,descs,certs,proofs=inventory(raw,catalog,catalog_ref,source_ref,accesses)
 if all(t['kind']=='finite' and len(t['members'])==1 for t in templates.values()):
  return old.derive(raw,catalog,catalog_ref=catalog_ref,source_ref=source_ref,workflow_id=workflow_id)
 if all(t['kind']=='finite' for t in templates.values()):
  result=finite_frame_groups(accesses,[e for e in bind['events'] if e['pre']['workflow_identity']['workflow_id']==workflow_id],templates,descs,certs,proofs,workflow_id)
 else:
  assert all(t['kind']=='output_tree' for t in templates.values())
  prior=visits.derive(raw,catalog,workflow_id);assert not prior['unknown_access_ids'] and not prior['singleton_dynamic_blocks']
  byid={a['access_id']:a for a in accesses};groups=[]
  for g in prior['groups']:
   ts=[t for t in templates.values() if t['block_id']==g['block_id']];assert len(ts)==1;t=ts[0]
   aa=[byid[k] for k in g['native_access_ids']];pp=[p for p in proofs if p['template_key']==t['template_key'] and p['read_site_id'] in {a['read_site_id'] for a in aa}]
   groups.append(dict(dynamic_sqlblock_id=g['instance_id'],template_key=t['template_key'],block_id=t['block_id'],kind='output_tree',native_access_ids=g['native_access_ids'],origin_ids=sorted({o for a in aa for o in a['native_query_origins']}),member_ids=sorted({p['member_id'] for p in pp}),evidence_method='runtime_observed_native_demand',entry_identity_evidence='exact_runtime_tree_activation_origin',actual_binding=True))
  result=dict(groups=groups,uncovered_access_ids=[],unknowns=[],entry_identity_counts=dict(exact_runtime_tree_activation_origin=len(groups)))
 result.update(templates=list(templates.values()),member_proofs=proofs,proof_refs=dict(catalog=catalog_ref,source=source_ref),original_snapshot_truncation=[dict(truncated=e['snapshot'].get('truncated'),dropped_bindings=e['snapshot'].get('dropped_bindings'),dropped_entries=e['snapshot'].get('dropped_entries')) for e in raw['events'] if e['kind']=='sql_block_snapshot' and e.get('workflow_id')==workflow_id and 'snapshot' in e])
 return result
