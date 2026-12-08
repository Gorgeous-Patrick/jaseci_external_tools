"""Dynamic semantic entries from native demands and a complete passive bind trace.

The capped production registry is never modified or relabeled complete. A
candidate identity is not a binding: it counts only after an exact native
member demand. Conditional entries additionally require an earlier demanded
root in the same invocation and the compiled conditional rule.
"""
import hashlib
import json
from collections import Counter, defaultdict
from uuid import UUID
import analyze
import member_proofs as mapper


def candidate_id(stats_key,scope,epoch,actor,origin,kind):
    UUID(origin)
    if actor is not None: UUID(actor)
    assert type(scope) is str and scope and int(epoch)>0
    return hashlib.sha256(json.dumps([stats_key,scope,int(epoch),actor,
        None if kind=='output_tree' else origin]).encode()).hexdigest()


def derive_single_member_entries(accesses,templates,proofs,workflow_id):
    """Count executions of uniquely proven finite single-Access blocks.

    An actual resolver event is sufficient here even when it reads memory and
    has no SQL-cache key. Repeated events are repeated executions, regardless
    of whether a bounded cache registry reused the same binding. This rule
    never applies to a multi-member or recursive whole-tree block.
    """
    bytemplate={t['template_key']:t for t in templates}
    bysite=defaultdict(list)
    for p in proofs:bysite[p['read_site_id']].append(p)
    groups=[];covered=set();unknown=[];seen=set()
    for a in accesses:
        aid=a['access_id'];assert aid not in seen;seen.add(aid)
        candidates={}
        for p in bysite.get(a.get('read_site_id'),[]):
            t=bytemplate[p['template_key']];members=t['members']
            if (t['kind']=='finite' and len(members)==1 and members[0]['required'] is True
                    and p['member_id']==members[0]['member_id']
                    and p.get('certificate_key')==t.get('certificate_key')):
                candidates[t['template_key']]=(t,p)
        if not candidates:continue
        if len(candidates)!=1 or a.get('status')!='returned' or not a.get('invocation_id'):
            unknown.append(dict(access_id=aid,reason='ambiguous_or_incomplete_single_member_execution'));continue
        t,p=next(iter(candidates.values()))
        cid=hashlib.sha256(json.dumps([workflow_id,aid,t['template_key']],separators=(',',':')).encode()).hexdigest()
        origins=sorted({o for k in a.get('cache_keys',[]) if k.get('key_status')=='exact' for o in k.get('origin_ids',[])})
        groups.append(dict(dynamic_sqlblock_id=cid,template_key=t['template_key'],block_id=t['block_id'],
            kind='finite',native_access_ids=[aid],origin_ids=origins,member_ids=[p['member_id']],
            evidence_method='runtime_observed_native_demand',entry_identity_evidence='single_member_native_execution',
            actual_binding=None,origin_identity_status='observed_cache_key' if origins else 'not_required_for_single_member_execution',
            invocation_id=a['invocation_id'],operation_id=a['operation_id'],
            identity_semantics='dynamic_execution_not_cache_binding',member_proof=p))
        covered.add(aid)
    return dict(groups=groups,uncovered_access_ids=sorted(seen-covered),unknowns=unknown,
        entry_identity_counts=dict(single_member_native_execution=len(groups)),
        entry_proofs=[dict(access_id=g['native_access_ids'][0],dynamic_sqlblock_id=g['dynamic_sqlblock_id'],
            entry_identity_evidence=g['entry_identity_evidence']) for g in groups])


def derive_join(accesses,attempts,descriptors,templates,proofs,conditional_rules):
    """Pure join; caller supplies hash-validated catalog/member proofs."""
    bytemplate={t['template_key']:t for t in templates}
    candidates={}; contexts=defaultdict(list); unknown=[]
    for event in attempts:
        pre,post=event['pre'],event['post'];desc=pre.get('descriptor')
        if desc is None:
            assert pre.get('projection_sql_block_id') is None
            continue
        key=mapper.runtime_stats_key(desc)
        assert key in descriptors and desc in descriptors[key]
        frame=pre['business_frame'].get('invocation_id')
        assert frame and pre['business_frame'].get('frame_status') in ('tracked','entry_frame_position_unavailable')
        op=pre['operation_id'];actor=pre['actor_id'];epoch=pre['epoch_id'];origin=pre['origin_id']
        cid=candidate_id(key,pre['scope_key'],epoch,actor,origin,desc['kind'])
        assert post['status'] in ('accepted_binding','declined')
        accepted=post['status']=='accepted_binding'
        if accepted:
            assert post['returned_instance_id']==cid and post['template_key']==key
            assert all(post[k]==pre[k] for k in ('actor_id','origin_id','epoch_id','scope_key'))
            assert post['member_ids']==[m['member_id'] for m in desc['members']]
        context=(op,frame,actor,epoch,origin)
        existing=candidates.get((cid,context))
        if existing:
            assert existing['context']==context and existing['template_key']==key
            existing['actual_binding'] |= accepted
            existing['before']=min(existing['before'],pre['native_event_sequence_before'])
        else:
            existing=dict(candidate_id=cid,template_key=key,context=context,
                scope=pre['scope_key'],before=pre['native_event_sequence_before'],
                actual_binding=accepted,descriptor=desc,attempt_seqs=[])
            candidates[(cid,context)]=existing;contexts[context].append(existing)
        existing['attempt_seqs'].append(event['attempt_seq'])
    proof_by_site=defaultdict(list)
    for p in proofs:proof_by_site[p['read_site_id']].append(p)
    groups={}; covered=set(); entry_proofs=[]; demanded_contexts=set()
    for access in sorted(accesses,key=lambda a:a['seq']):
        aid=access['access_id'];siteproofs=proof_by_site.get(access.get('read_site_id'),[])
        if not siteproofs:continue
        if access.get('status')!='returned' or not access.get('invocation_id'):
            unknown.append(dict(access_id=aid,reason='missing_completed_native_frame'));continue
        possibilities=[];origins=set()
        for keyrow in access.get('cache_keys',[]):
            if keyrow.get('key_status')!='exact':continue
            for origin in keyrow.get('origin_ids',[]):
                origins.add(origin)
                ctx=(access['operation_id'],access['invocation_id'],keyrow['actor_id'],keyrow['epoch_id'],origin)
                for proof in siteproofs:
                    tk=proof['template_key'];template=bytemplate[tk]
                    members=[m for m in template['members'] if m['member_id']==proof['member_id']]
                    if len(members)!=1 or not analyze._proof_matches(access,keyrow,members[0],template,proof):continue
                    direct=[c for c in contexts.get(ctx,[]) if c['template_key']==tk and c['before']<access['seq']]
                    for c in direct:possibilities.append((c,proof,origin,'accepted_binding' if c['actual_binding'] else 'cap_declined_candidate',None))
                    if direct:continue
                    rule=conditional_rules.get((tk,proof['member_id']))
                    if rule is None:continue
                    roots=[c for c in contexts.get(ctx,[]) if c['descriptor'].get('certificate_key')==rule['certificate_key']
                        and c['descriptor']['block_id']==rule['root_block_id'] and c['before']<access['seq']
                        and (c['candidate_id'],ctx) in demanded_contexts]
                    if len(roots)==1:
                        root=roots[0]
                        cid=candidate_id(tk,root['scope'],ctx[3],ctx[2],origin,template['kind'])
                        derived=dict(candidate_id=cid,template_key=tk,context=ctx,scope=root['scope'],
                            before=root['before'],actual_binding=False,attempt_seqs=root['attempt_seqs'])
                        possibilities.append((derived,proof,origin,'conditional_compiler_native_entry',root['candidate_id']))
        unique={(c['candidate_id'],p['member_id'],origin):(c,p,origin,kind,parent)
                for c,p,origin,kind,parent in possibilities}
        matched={x[2] for x in unique.values()}
        ids={x[0]['candidate_id'] for x in unique.values()}
        if not origins or matched!=origins or len(ids)!=1 or len(unique)!=len(origins):
            unknown.append(dict(access_id=aid,reason='ambiguous_or_unmatched_certified_entry',candidate_count=len(unique)))
            continue
        c,proof,origin,kind,parent=next(iter(unique.values()));template=bytemplate[c['template_key']]
        g=groups.setdefault(c['candidate_id'],dict(dynamic_sqlblock_id=c['candidate_id'],template_key=c['template_key'],
            block_id=template['block_id'],kind=template['kind'],native_access_ids=[],origin_ids=[],member_ids=[],
            evidence_method='runtime_observed_native_demand',entry_identity_evidence=kind,
            actual_binding=c['actual_binding'],binding_attempt_seqs=list(c['attempt_seqs']),parent_entry_id=parent))
        g['native_access_ids'].append(aid)
        g['actual_binding'] |= c['actual_binding']
        g['binding_attempt_seqs']=sorted(set(g['binding_attempt_seqs'])|set(c['attempt_seqs']))
        g['origin_ids']=sorted(set(g['origin_ids'])|origins)
        g['member_ids']=sorted(set(g['member_ids'])|{x[1]['member_id'] for x in unique.values()})
        entry_proofs.append(dict(access_id=aid,dynamic_sqlblock_id=c['candidate_id'],entry_identity_evidence=kind,
            operation_id=access['operation_id'],invocation_id=access['invocation_id'],actor_id=c['context'][2],
            epoch_id=c['context'][3],scope_key=c['scope'],parent_entry_id=parent,native_seq=access['seq'],
            bind_boundary_seq=c['before']))
        covered.add(aid)
        demanded_contexts.add((c['candidate_id'],c['context']))
    return dict(groups=list(groups.values()),uncovered_access_ids=sorted({a['access_id'] for a in accesses}-covered),
        unknowns=unknown,entry_proofs=entry_proofs,
        entry_identity_counts=dict(Counter(g['entry_identity_evidence'] for g in groups.values())))


def derive(raw,catalog,*,catalog_ref,source_ref,workflow_id):
    bind=raw['sql_block_bind_attempts']
    assert raw['bind_attempt_capture_passed'] and raw['dropped']==0
    assert bind['complete'] and bind['capture_errors']==bind['dropped_attempts']==0
    assert bind['total_attempts']==bind['recorded_attempts']==len(bind['events'])
    accesses=[e for e in raw['events'] if e['kind']=='native_access' and e.get('workflow_id')==workflow_id]
    attempts=[e for e in bind['events'] if e['pre']['workflow_identity']['workflow_id']==workflow_id]
    descriptors=defaultdict(list);templates={};conditional={}
    for walker in catalog['walkers']:
        if walker.get('walker_role')!='business_entry':
            continue  # Same explicit business scope as the frozen member mapper.
        for block in walker['blocks']:
            desc=block['descriptor'];key=mapper.runtime_stats_key(desc)
            descriptors[key].append(desc)
            template=dict(template_key=key,stats_key=key,block_id=desc['block_id'],kind=desc['kind'],
                certificate_key=desc.get('certificate_key'),source_key=desc['source_key'],members=desc['members'])
            if key in templates:assert templates[key]==template
            templates[key]=template
            for mapped in block.get('member_source_map',[]):
                if mapped.get('conditional_transition') is not True or mapped.get('origin_rule') is not None:continue
                certs=[c for c in walker.get('recursive_calls',{}).values()
                    if c.get('source_digest')==desc.get('certificate_key') and
                    desc['block_id']==c.get('sql_block_id','')+':continuation']
                assert len(certs)==1
                cert=certs[0]
                rules=[r for r in cert['rules'] if str(r['rule_id'])==str(mapped['rule_id'])
                    and r.get('conditional_transition') is True and r.get('origin_rule') is None]
                assert len(rules)==1
                conditional[(key,mapped['member_id'])]=dict(certificate_key=desc['certificate_key'],root_block_id=cert['sql_block_id'])
    # Compatibility input to the existing pure site mapper, NOT a runtime
    # registry snapshot. No instances/activations/coverage are synthesized.
    inventory=dict(schema='derived_catalog_template_inventory',templates=list(templates.values()),
        truncated=False,dropped_bindings=0,dropped_entries=0)
    proofs=mapper.build_member_proofs(catalog,[inventory],accesses,source_ref=source_ref,catalog_ref=catalog_ref)
    assert proofs['member_map_complete']
    if all(t['kind']=='finite' and len(t['members'])==1 and t['members'][0]['required'] is True for t in templates.values()):
        result=derive_single_member_entries(accesses,list(templates.values()),proofs['member_proofs'],workflow_id)
    else:
        result=derive_join(accesses,attempts,descriptors,list(templates.values()),proofs['member_proofs'],conditional)
    result.update(templates=list(templates.values()),member_proofs=proofs['member_proofs'],
        attempt_counts={k:v for k,v in bind.items() if k!='events'},
        proof_refs=dict(catalog=catalog_ref,source=source_ref,template_inventory_basis='compiler-only lookup; entries require native demand'),
        original_snapshot_truncation=[dict(truncated=e['snapshot'].get('truncated'),
            dropped_bindings=e['snapshot'].get('dropped_bindings'),dropped_entries=e['snapshot'].get('dropped_entries'))
            for e in raw['events'] if e['kind']=='sql_block_snapshot' and e.get('workflow_id')==workflow_id and 'snapshot' in e])
    return result
