"""Read actual persisted typed anchors; content-address full evidence once per state."""
import hashlib
import json
from state_keys import wiki_key, edge_sort
from pathlib import Path

KINDS={
 'snb':{'Person','Place','Forum','Message','Organization','Tag','TagClass'},
 'tpch':{'Region','Nation','Part','Supplier','PartSupp','Customer','Order','LineItem'},
 'tpcc':{'Warehouse','District','Customer','History','Item','Stock','Order','OrderLine'},
 'wikipedia':{'WikiUser','UserGroup','Page','PageRestriction','IPBlock','Text','Revision','Watch','RecentChange','Log'}}


def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()

def content_address(directory,value,label):
    raw=encoded(value);digest=hashlib.sha256(raw).hexdigest();path=Path(directory)/(label+'-'+digest+'.json')
    if path.exists():
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError('Existing state evidence corrupted')
    else:
        with path.open('xb') as file:file.write(raw)
    return {'path':str(path),'sha256':digest}


def inspect_state(family: str,roots: dict,state_store: str) -> dict:
    from jaclang import JacRuntimeInterface as Jac
    if family not in KINDS:raise ValueError('Unknown family')
    directory=Path(state_store).resolve()
    if not (directory/'owner.json').is_file():raise ValueError('State store is not an explicitly owned evidence directory')
    rows=Jac.get_context().mem.store.rows('SELECT id::text,kind,arch_type,root_id::text,src::text,dst::text,props,undirected FROM anchors ORDER BY seq',{})
    state,names,node_count,edge_count=project_rows(family,roots,rows)
    state_ref=content_address(directory,state,'state')
    identity_ref=content_address(directory,{logical:native for native,logical in names.items()},'identities')
    return {'state':state_ref,'identities':identity_ref,'domain_nodes':node_count,'domain_edges':edge_count,'ownership':'passed'}


def project_rows(family, roots, rows):
    """Project all domain and incident/root edges, preserving multiplicity.

    Unexpected foreign endpoints fail closed. Missing, duplicate, reversed, or
    rewired edges remain visible to the independent expected-state comparator.
    """
    nodes={};edge_rows=[]
    for identity,kind,arch_type,owner,source,target,props,undirected in rows:
        if kind=='NodeAnchor' and arch_type in KINDS[family]:
            props=json.loads(props) if isinstance(props,str) else props
            fields={k:v for k,v in props['archetype'].items() if k not in {'__type__','__module__'}}
            nodes[identity]={'type':arch_type,'fields':fields,'owner':owner}
        elif kind=='EdgeAnchor':
            props=json.loads(props) if isinstance(props,str) else props
            edge_rows.append({'owner':owner,'undirected':undirected,'source':source,'target':target,'type':arch_type,'fields':{k:v for k,v in props['archetype'].items() if k not in {'__type__','__module__'}}})
    parents={r['target']:r['source'] for r in edge_rows if r['source'] in nodes and r['target'] in nodes and r['type'] in {'GenericEdge','Placed'}}
    names={};counters={};seen_names=set()
    for identity,row in nodes.items():
        kind,p=row['type'],row['fields']
        if family=='snb':
            field,prefix={'Person':('person_id','person'),'Place':('place_id','place'),'Forum':('forum_id','forum'),'Message':('message_id','message'),'Organization':('organization_id','organization'),'Tag':('tag_id','tag'),'TagClass':('class_id','class')}[kind]
            name=prefix+':'+str(p[field])
        elif family=='tpch':
            keys,prefix={'Region':(['r_regionkey'],'region'),'Nation':(['n_nationkey'],'nation'),'Part':(['p_partkey'],'part'),'Supplier':(['s_suppkey'],'supplier'),'PartSupp':(['ps_partkey','ps_suppkey'],'partsupp'),'Customer':(['c_custkey'],'customer'),'Order':(['o_orderkey'],'orders'),'LineItem':(['l_orderkey','l_linenumber'],'lineitem')}[kind]
            name=prefix+':'+':'.join(str(p[k]) for k in keys)
        elif family=='tpcc':
            if kind=='Warehouse':name='warehouse:'+str(p['w_id'])
            elif kind=='District':name='district:'+str(p['d_id'])
            elif kind=='Customer':name='customer:'+str(nodes[parents[identity]]['fields']['d_id'])+':'+str(p['c_id'])
            elif kind=='Order':name='order:'+str(p['o_d_id'])+':'+str(p['o_id'])
            elif kind=='OrderLine':
                parent=nodes[parents[identity]]['fields'];name='line:'+str(parent['o_d_id'])+':'+str(parent['o_id'])+':'+str(p['ol_number'])
            elif kind=='Stock':name='stock:'+str(p['s_i_id'])
            elif kind=='Item':name='item:'+str(p['i_id'])
            elif kind=='History':counters[kind]=counters.get(kind,0)+1;name='history:'+str(counters[kind])
        else:name=wiki_key(kind,p)
        if name in seen_names:raise AssertionError('Duplicate logical native record '+name)
        seen_names.add(name)
        names[identity]=name
        expected_owner=roots['catalog'] if family=='tpcc' and kind=='Item' else roots['primary']
        if str(row['owner']).replace('-','')!=str(expected_owner).replace('-',''):raise AssertionError('Native ownership mismatch '+name)
    if family=='wikipedia':
        tables={kind:[] for kind in sorted(KINDS[family])}
        for row in nodes.values():tables[row['type']].append(row['fields'])
        for values in tables.values():values.sort(key=lambda r:json.dumps(r,sort_keys=True))
        state={'tables':tables,'edges':[],'root_edges':[]}
    else:
        state={'nodes':sorted([dict(id=names[key],type=row['type'],fields=row['fields']) for key,row in nodes.items()],key=lambda r:r['id']),'edges':[],'root_edges':[]}
    normalize=lambda value:str(value).replace('-','')
    root_names={normalize(value):'$root:'+key for key,value in roots.items()}
    def endpoint(value):
        if value in names:return names[value]
        key=normalize(value)
        if key in root_names:return root_names[key]
        raise AssertionError('Unexpected endpoint incident to benchmark graph '+str(value))
    for row in edge_rows:
        if row['source'] not in names and row['target'] not in names:continue
        source,target=endpoint(row['source']),endpoint(row['target'])
        expected_owner=roots['catalog'] if family=='tpcc' and (source=='$root:catalog' or target=='$root:catalog') else roots['primary']
        if normalize(row['owner'])!=normalize(expected_owner):raise AssertionError('Native edge ownership mismatch')
        value=dict(source=source,target=target,type=row['type'],fields=row['fields'],undirected=row['undirected'])
        if source.startswith('$root:') or target.startswith('$root:'):state['root_edges'].append(value)
        else:
            if family=='tpcc' and value['type']=='GenericEdge':value['type']=None
            if family!='snb':value.pop('fields')
            state['edges'].append(value)
    for key in ['edges','root_edges']:state[key].sort(key=edge_sort)
    return state,names,len(nodes),len(state['edges'])
