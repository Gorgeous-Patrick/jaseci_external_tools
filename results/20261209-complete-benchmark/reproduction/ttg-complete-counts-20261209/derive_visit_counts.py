"""Dynamic native demand counts; no static-template-as-instance substitution."""
from pathlib import Path
import hashlib


def derive(raw, catalog, workflow_id):
    events=[e for e in raw['events'] if e.get('workflow_id')==workflow_id]
    accesses=[e for e in events if e['kind']=='native_access']
    assert accesses and all(e['status']=='returned' for e in accesses)
    assert len({e['access_id'] for e in accesses})==len(accesses)
    members=[]
    for walker in catalog['walkers']:
        if walker['walker_role']!='business_entry':continue
        for block in walker['blocks']:
            for m in block.get('member_source_map',[]):
                path=Path(m['source_file'])
                assert hashlib.sha256(path.read_bytes()).hexdigest()==m['source_sha256']
                members.append((block['descriptor'],m))
    snapshots=[e for e in events if e['kind']=='sql_block_snapshot' and e.get('snapshot_status')=='captured']
    assert all(not e['snapshot'].get('truncated') for e in snapshots)
    groups={};singletons=[];unknown=[];matched=[]
    for access in accesses:
        candidates=[(b,m) for b,m in members if m['source_file']==access.get('source_file')
                    and m['line']==access.get('source_line') and m['column']==access.get('source_column')
                    and m['ability']==access.get('function','').rsplit('.',1)[-1]]
        if len(candidates)!=1:
            singletons.append(dict(access_id=access['access_id'],reason='no_unique_certified_member'))
            continue
        block,member=candidates[0]
        matched.append(access['access_id'])
        if block['kind']=='finite':
            # One conditional native read execution is one singleton dynamic
            # block. It is not a single shared instance across all origins.
            singletons.append(dict(access_id=access['access_id'],block_id=block['block_id'],
                reason='executed_conditional_singleton',origin_ids=access.get('native_query_origins')))
            continue
        origins=access.get('native_query_origins')
        bindings={}
        for event in snapshots:
            if event.get('operation_id')!=access.get('operation_id'):continue
            for instance in event['snapshot']['instances']:
                if instance['block_id']!=block['block_id']:continue
                activated={a['origin'] for a in instance['activations'] if member['member_id'] in a['member_ids']}
                if origins and set(origins)<=activated:bindings[instance['instance_id']]=instance
        if len(bindings)!=1:
            # No invented grouping when a runtime binding is absent (Off),
            # ambiguous, or lacks this exact observed native demand origin.
            unknown.append(access['access_id']);continue
        instance=next(iter(bindings.values()))
        group=groups.setdefault(instance['instance_id'],dict(instance_id=instance['instance_id'],
            block_id=block['block_id'],operation_id=access['operation_id'],native_access_ids=[]))
        group['native_access_ids'].append(access['access_id'])
    jobs=[e for e in events if e['kind']=='visit_job_submitted']
    region_ids={e['job']['sql_region_instance_id'] for e in jobs if e['job'].get('sql_region_instance_id')}
    assert all(e['job'].get('sql_region_id') for e in jobs if e['job'].get('sql_region_instance_id'))
    covered=sum(len(g['native_access_ids']) for g in groups.values())
    assert covered+len(singletons)+len(unknown)==len(accesses)
    return dict(native_accesses=len(accesses),dynamic_certified_group_count=len(groups),
        groups=list(groups.values()),singleton_dynamic_blocks=singletons,
        unknown_access_ids=unknown,certified_source_matched_accesses=len(matched),
        dynamic_effective_sqlblocks=(len(groups)+len(singletons) if not unknown else None),
        actual_submitted_sqlregions=len(region_ids),sql_region_instance_ids=sorted(region_ids),
        actual_submitted_jobs=len(jobs),
        method='Exact native resolver events + hash-bound compiler member sites + per-operation runtime activation/origin joins; conditional singletons counted per actual execution; unknown stays null.')
