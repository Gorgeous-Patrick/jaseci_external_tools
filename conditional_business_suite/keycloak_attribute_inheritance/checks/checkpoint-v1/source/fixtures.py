"""Fixed matching positions and separate attribute rows; no inherited values."""
import random


def make_fixture(scale='moderate',seed=42):
    depth,groups={'small':(4,2),'moderate':(16,4),'larger':(48,8)}[scale]
    nodes=[dict(id='user:0',type='UserAccount',fields=dict(key='user:0')),
           dict(id='group:shared',type='Group',fields=dict(key='group:shared',port_order=groups,parent_key=None))]
    edges=[dict(source='@actor',type='SuiteEntry',target='user:0')]
    for branch in range(groups):
        for level in range(depth):
            key=f'group:{branch}:{level}'
            parent=f'group:{branch}:{level+1}' if level+1<depth else 'group:shared'
            nodes.append(dict(id=key,type='Group',fields=dict(key=key,port_order=branch,parent_key=parent)))
            edges.append(dict(source=key,type='ParentGroup',
                target=parent))
        edges.append(dict(source='user:0',type='MemberOf',target=f'group:{branch}:0'))
    position=0
    def attr(owner,name,value):
        nonlocal position
        key=f'attribute:{position}'
        nodes.append(dict(id=key,type='Attribute',fields=dict(
            key=key,name=name,value=value,position=position)))
        edges.append(dict(source=owner,type='HasAttribute',target=key));position+=1
    attr('user:0','local','en');attr('user:0','local','en');attr('user:0','local','fr')
    attr('group:0:1','near','first-parent')
    attr('group:shared','distant','ancestor')
    attr('user:0','shared','user');attr('user:0','shared','user')
    attr('group:shared','shared','common');attr('group:shared','shared','common')
    for branch in range(groups):
        attr(f'group:{branch}:0','shared',f'team-{branch}')
        attr(f'group:{branch}:{depth//2}','unrelated','irrelevant')
    rng=random.Random(seed);rng.shuffle(nodes);rng.shuffle(edges)
    return dict(nodes=nodes,edges=edges,metadata=dict(scale=scale,seed=seed,
        constructed_stress_fixture=True,groups_per_user=groups,private_chain_depth=depth,
        shared_ancestor=True,maximum_group_entries_per_chain=depth+1,
        group_stream_order='ascending port_order; upstream does not guarantee this order',
        attribute_rows_are_separate=True))


def operations():
    return [dict(op_id=name,walker='AttributeRead',target_key='user:0',
        body=dict(attribute_name=attribute,aggregate=aggregate))
        for name,attribute,aggregate in [('local','local',False),('near','near',False),
            ('distant','distant',False),('absent','absent',False),('aggregate','shared',True)]]
