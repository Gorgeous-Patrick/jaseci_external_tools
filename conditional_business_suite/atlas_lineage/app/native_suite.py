"""Excluded native setup/inspection; typed relationship properties are preserved."""
from collections import Counter
from dataclasses import fields
import json
import os
from pathlib import Path
from jaclang import JacRuntimeInterface as Jac


def import_graph(node_types,edge_types,roots):
    fixture=json.loads((Path(os.environ['TTG_DATASET'])/'fixture.json').read_text())
    if set(roots)!={'user:0'}:raise ValueError('Exactly one bound authenticated actor required')
    context=Jac.get_context();actor=str(context.user_root.id)
    if actor.replace('-','')!=str(roots['user:0']).replace('-',''):
        raise ValueError('Importer root differs from authenticated actor')
    objects={};mapping={}
    for row in fixture['nodes']:
        obj=node_types[row['type']](**row['fields']);Jac.save(obj)
        objects[row['id']]=obj;mapping[row['id']]=Jac.object_ref(obj)
    objects['@actor'] = Jac.root()
    for edge in fixture['edges']:
        Jac.connect(objects[edge['source']], objects[edge['target']], edge_types[edge['type']](**edge.get('fields', {})))
    if context.diagnostics:raise AssertionError('Native import permission diagnostics')
    return mapping


def inspect_graph(mapping):
    objects={}
    for key,native_id in mapping.items():
        obj=Jac.get_object(native_id)
        if obj is None:raise AssertionError('Missing native node: '+key)
        objects[key]={'type':type(obj).__name__,
                      'fields':{f.name:getattr(obj,f.name)for f in fields(obj)if not f.name.startswith('_')}}
    reverse={str(value).replace('-',''):key for key,value in mapping.items()}
    context=Jac.get_context();actor=str(context.user_root.id).replace('-','')
    store=context.mem.store
    node_rows=store.rows(
        "SELECT id::text, arch_type, root_id::text FROM anchors WHERE kind = 'NodeAnchor'",{})
    physical_nodes=[];root_ids=[]
    for native_id,kind,owner in node_rows:
        uid=str(native_id).replace('-','')
        if kind=='Root':root_ids.append(uid);continue
        physical_nodes.append(dict(key=reverse.get(uid,'@unmapped:'+uid),type=kind,
                                   owner=None if owner is None else str(owner).replace('-','')))
    rows=store.rows(
        "SELECT src::text, arch_type, dst::text, undirected, root_id::text, props->'archetype' FROM anchors WHERE kind = 'EdgeAnchor'",{})
    edges=[]
    def endpoint(value):
        uid=str(value).replace('-','')
        return '@actor' if uid==actor else reverse.get(uid,'@unmapped:'+uid)
    for source,kind,target,undirected,owner,properties in rows:
        # Native store.rows returns JSONB expressions as text on this transport.
        if isinstance(properties, str):
            properties = json.loads(properties)
        if type(properties) is not dict:
            raise AssertionError('Edge archetype properties must be a JSON object')
        edges.append(dict(source=endpoint(source),target=endpoint(target),type=kind,
                          fields={k:v for k,v in properties.items() if not k.startswith('_')},
                          undirected=bool(undirected),owner=None if owner is None else str(owner).replace('-','')))
    return dict(nodes=objects,edges=edges,physical_nodes=physical_nodes,actor=actor,root_ids=root_ids,
                type_counts=dict(Counter(v['type']for v in objects.values())))
