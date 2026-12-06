"""Independent recursive record oracle; never imports Jac business code."""
from collections import defaultdict
from fractions import Fraction


def validate_fixture(fixture):
    rows={n['id']:n for n in fixture['nodes']}
    if len(rows)!=len(fixture['nodes']):raise ValueError('Duplicate logical ID')
    if any(n['type']=='Product' and n['fields']['is_virtual'] for n in rows.values()):raise ValueError('Virtual/substitution scope unsupported')
    parents=defaultdict(list);targets=defaultdict(list);facilities=defaultdict(list)
    for e in fixture['edges']:
        a,b=rows[e['source']],rows[e['target']]
        signature=(a['type'],e['type'],b['type'])
        if signature==('Product','HasAssoc','ProductAssoc'):parents[e['target']].append(e['source'])
        elif signature==('ProductAssoc','Component','Product'):targets[e['source']].append(e['target'])
        elif signature==('Product','HasFacility','ProductFacility'):facilities[e['source']].append(e['target'])
        else:raise ValueError('Unsupported topology')
    graph=defaultdict(list);tie=set()
    for key,n in rows.items():
        if n['type']!='ProductAssoc':continue
        f=n['fields']
        if len(parents[key])!=1 or targets[key]!=[f['to_key']]:raise ValueError('Association foreign-key mismatch')
        if f['from_tick']>f['thru_tick']:raise ValueError('Reversed validity')
        order=(parents[key][0],f['sequence'],f['to_key'])
        if order in tie:raise ValueError('Ambiguous upstream sequence/target order')
        tie.add(order);graph[parents[key][0]].append(f['to_key'])
    active=set();done=set()
    def visit(p):
        if p in active:raise ValueError('Cyclic BOM outside accepted input domain')
        if p in done:return
        active.add(p)
        for child in graph[p]:visit(child)
        active.remove(p);done.add(p)
    for p in graph.copy():visit(p)
    return dict(passed=True,nodes=len(rows),edges=len(fixture['edges']),nonvirtual=True,acyclic=True)


def reference(fixture,operation):
    validate_fixture(fixture);rows={r['id']:r['fields'] for r in fixture['nodes']}
    assocs=defaultdict(list);target={};facilities=defaultdict(list)
    for e in fixture['edges']:
        if e['type']=='HasAssoc':assocs[e['source']].append(rows[e['target']])
        elif e['type']=='Component':target[e['source']]=e['target']
        elif e['type']=='HasFacility':facilities[e['source']].append(rows[e['target']])
    b=operation['body'];date=b['as_of'];result=[];expanded=[];reads=[];cache={}
    def emit(p,qty,path,assoc=None,managed=False):
        result.append(dict(product=p,association=assoc,path=path,depth=len(path),quantity=float(qty),warehouse_managed=managed))
    def warehouse(p):
        if rows[p]['product_type']=='WIP':return False
        if p not in cache:cache[p]=facilities[p];reads.append(p)
        return any(f['minimum_stock'] is not None and f['reorder_quantity'] is not None for f in cache[p])
    def expand(p,qty,path):
        expanded.append(p)
        valid=[a for a in assocs[p] if a['assoc_type']==b['assoc_type'] and a['from_tick']<=date<a['thru_tick']]
        for a in sorted(valid,key=lambda a:(a['sequence'],a['to_key'])):
            child=target[a['key']];managed=warehouse(child);scrap=a['scrap_percent']
            factor=1 if scrap is None or not -100<scrap<100 else 1+Fraction(str(scrap))/100
            amount=qty*Fraction(str(a['quantity']))*factor;nextpath=path+[a['key']]
            emit(child,amount,nextpath,a['key'],managed)
            if not managed:expand(child,amount,nextpath)
    quantity=Fraction(str(b['quantity']));emit(fixture['entry'],quantity,[]);expand(fixture['entry'],quantity,[])
    return dict(components=result,expanded_products=expanded,facility_cache_misses=reads)
