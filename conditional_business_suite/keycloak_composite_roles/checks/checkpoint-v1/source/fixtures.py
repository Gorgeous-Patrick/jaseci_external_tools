"""Constructed directed role graphs; fixed early/nested/miss targets."""
import random


def make_fixture(scale='moderate',seed=42):
    count={'small':31,'moderate':255,'larger':1023}[scale]
    nodes=[dict(id=f'role:{i}',type='Role',fields=dict(key=f'role:{i}',ordinal=i)) for i in range(count)]
    nodes.append(dict(id='role:outside',type='Role',fields=dict(key='role:outside',ordinal=count)))
    pairs={(f'role:{i}',f'role:{j}') for i in range(count) for j in (2*i+1,2*i+2) if j<count}
    pairs.update({('role:2','role:3'),('role:5','role:0')})
    edges=[dict(source=s,type='Composite',target=t) for s,t in sorted(pairs)]
    edges.append(dict(source='@actor',type='SuiteEntry',target='role:0'))
    rng=random.Random(seed);rng.shuffle(nodes);rng.shuffle(edges)
    return dict(nodes=nodes,edges=edges,metadata=dict(scale=scale,seed=seed,
        constructed_stress_fixture=True,role_nodes=count+1,shared_role=True,cycle=True,
        composite_boolean_stored=False,
        ordering='ascending ordinal is declared port order; Java HashSet order unspecified'))


def operations(scale='moderate'):
    count={'small':31,'moderate':255,'larger':1023}[scale]
    return [dict(op_id=name,walker='HasRole',target_key='role:0',body=dict(target_role=target))
            for name,target in [('direct','role:0'),('early','role:1'),
                ('nested',f'role:{count-1}'),('miss','role:outside')]]
