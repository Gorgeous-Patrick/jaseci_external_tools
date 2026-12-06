"""Constructed dictionaries, not patient data or an official OpenMRS scale."""
import random


def make_fixture(scale='moderate', seed=42):
    sets = {'small':7, 'moderate':63, 'larger':255}[scale]
    rng = random.Random(seed)
    nodes = [dict(id=f'set:{i}',type='Concept',fields=dict(
        key=f'set:{i}',is_set=True,retired=i % 11 == 0)) for i in range(sets)]
    nodes += [dict(id=f'leaf:{i}',type='Concept',fields=dict(
        key=f'leaf:{i}',is_set=False,retired=i % 7 == 0)) for i in range(2*sets)]
    nodes.append(dict(id='set:empty',type='Concept',fields=dict(
        key='set:empty',is_set=True,retired=False)))
    edges = [dict(source='@actor',type='SuiteEntry',target='set:0')]
    def member(parent, child, order):
        key=f'member:{parent}:{order}'
        nodes.append(dict(id=key,type='ConceptMember',fields=dict(key=key,sort_weight=order*10)))
        edges.extend([dict(source=parent,type='HasMember',target=key),
                      dict(source=key,type='MemberConcept',target=child)])
    for i in range(sets):
        targets=[f'leaf:{2*i}']
        if 2*i+1<sets: targets.append(f'set:{2*i+1}')
        targets.append(f'leaf:{2*i+1}')
        if 2*i+2<sets: targets.append(f'set:{2*i+2}')
        if i==sets-1: targets += ['set:1','set:0','set:empty']  # shared/cycle/empty
        for order,target in enumerate(targets):member(f'set:{i}',target,order)
    # Physical import order is unrelated to the DAO's sortWeight contract.
    rng.shuffle(nodes);rng.shuffle(edges)
    return dict(nodes=nodes,edges=edges,metadata=dict(scale=scale,seed=seed,
        constructed_stress_fixture=True,set_nodes=sets+1,leaf_nodes=2*sets,
        ordering='sort_weight only; unique weights per parent in declared subset',
        shared_subset=True,cycle=True,retired_filter=False))


def operations():
    return [dict(op_id=name,walker='ConceptSetRead',body={},target_key=key)
            for name,key in [('expand_root','set:0'),('expand_shared','set:1'),('expand_leaf','leaf:0')]]
