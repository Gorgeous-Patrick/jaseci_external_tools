"""Independent record/BFS oracle, with exact rational positive UOM arithmetic."""
from collections import defaultdict
from fractions import Fraction


def validate_fixture(fixture):
    rows={n['id']:n for n in fixture['nodes']}
    if len(rows)!=len(fixture['nodes']):raise ValueError('Duplicate logical ID')
    owners=defaultdict(list);targets=defaultdict(list);boms=defaultdict(list);graph=defaultdict(list)
    for e in fixture['edges']:
        a,b=rows[e['source']],rows[e['target']];sig=(a['type'],e['type'],b['type'])
        if sig==('ManufacturingBOM','HasLine','BOMLine'):owners[e['target']].append(e['source'])
        elif sig==('BOMLine','Component','Product'):targets[e['source']].append(e['target'])
        elif sig==('Product','HasBOM','ManufacturingBOM'):
            if b['fields']['product_key']!=e['source']:raise ValueError('BOM product foreign key differs')
            if b['fields']['active'] and b['fields']['bom_type']=='phantom':boms[e['source']].append(e['target'])
        elif sig!=('ManufacturingBOM','ForVariant','Product'):raise ValueError('Unsupported topology')
    if any(len(v)>1 for v in boms.values()):raise ValueError('Multiple active product-specific phantom BOMs outside subset')
    for n in rows.values():
        f=n['fields']
        if n['type']=='BOMLine':
            if owners[n['id']]!=[f['bom_key']] or targets[n['id']]!=[f['product_key']]:raise ValueError('Line foreign key differs')
            if f['product_qty']<=0 or f['rounding']<=0 or f['uom_reference_units']<=0:raise ValueError('Positive quantity/UOM required')
            for childbom in boms[f['product_key']]:graph[f['bom_key']].append(childbom)
        elif n['type']=='ManufacturingBOM' and (f['product_qty']<=0 or f['uom_reference_units']<=0):raise ValueError('Invalid BOM yield/UOM')
    active=set();done=set()
    def check(b):
        if b in active:raise ValueError('BOM cycle outside valid upstream domain')
        if b in done:return
        active.add(b)
        for child in graph[b]:check(child)
        active.remove(b);done.add(b)
    for key in list(graph):check(key)
    return dict(passed=True,nodes=len(rows),edges=len(fixture['edges']),one_product_specific_phantom=True,acyclic=True)


def reference(fixture,operation):
    validate_fixture(fixture);rows={r['id']:r['fields'] for r in fixture['nodes']}
    lines=defaultdict(list);boms=defaultdict(list)
    for e in fixture['edges']:
        if e['type']=='HasLine':lines[e['source']].append(rows[e['target']])
        elif e['type']=='HasBOM':boms[e['source']].append(rows[e['target']])
    for key in lines:lines[key].sort(key=lambda r:(r['sequence'],r['key']))
    root=fixture['entry'];current={line['product_key'] for line in lines[root]};cache={};batches=[];queries=[]
    while current:
        current=current-set(cache)
        if not current:break
        batches.append(sorted(current));eligible={p for p in current if not rows[p]['is_service']}
        if eligible:queries.append(sorted(eligible))
        for p in current:
            matches=sorted((b for b in boms[p] if b['active'] and b['bom_type']=='phantom'),key=lambda r:(r['sequence'],r['key'])) if p in eligible else []
            cache[p]=matches[0] if matches else None
        current={line['product_key'] for p in eligible if cache[p] for line in lines[cache[p]['key']] if line['product_key'] not in cache}
    b=operation['body'];q=Fraction(str(b['quantity']));completed=[dict(bom=root,quantity=float(q),product_context=b['variant_key'],parent_line=None)];leaves=[];skipped=[]
    def dfs(bom,parent_product,amount,parent_line,path):
        for line in lines[bom]:
            route=path+[line['key']]
            if (not set(line['variant_required'])<=set(rows[parent_product]['variant_values'])
                or (line['no_variant_required'] and not set(line['no_variant_required']).intersection(b['never_values']))):
                skipped.append(route);continue
            quantity=amount*Fraction(str(line['product_qty']));child=cache[line['product_key']]
            if child:
                converted=quantity/Fraction(str(child['product_qty']))*Fraction(str(line['uom_reference_units']))/Fraction(str(child['uom_reference_units']))
                completed.append(dict(bom=child['key'],quantity=float(converted),product_context=parent_product,parent_line=line['key']))
                dfs(child['key'],line['product_key'],converted,line['key'],route)
            else:
                rounding=Fraction(str(line['rounding']));units=quantity/rounding
                rounded=((units.numerator+units.denominator-1)//units.denominator)*rounding
                leaves.append(dict(line=line['key'],product=line['product_key'],quantity=float(rounded),product_context=parent_product,parent_line=parent_line,path=route))
    dfs(root,b['variant_key'],q,None,[])
    return dict(boms_done=completed,lines_done=leaves,skipped_paths=skipped,preload_batches=batches,bom_query_batches=queries,cached_product_keys=sorted(cache))
