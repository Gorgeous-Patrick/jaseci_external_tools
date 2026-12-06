"""Constructed positive-quantity product-specific BOMs with existing batch BFS."""
SIZES={'moderate':3,'larger':5}

def make_fixture(scale='moderate',seed=42):
    levels=SIZES[scale];nodes=[];edges=[];products={};line_index=0
    def node(kind,key,**fields):nodes.append(dict(id=key,type=kind,fields=dict(key=key,**fields)));return key
    def product(key,index):
        products[key]=node('Product',key,is_service=(index%13==12),variant_values=['tone:red' if index%2==0 else 'tone:blue'])
        return key
    def bom(key,pkey,kind='phantom',active=True):
        return node('ManufacturingBOM',key,product_key=pkey,bom_type=kind,active=active,sequence=10,
                    product_qty=2.0,uom_reference_units=1.0)
    def line(bkey,pkey,seq):
        nonlocal line_index
        i=line_index;line_index+=1;key='line:'+str(i).zfill(5)
        node('BOMLine',key,bom_key=bkey,product_key=pkey,sequence=seq,
             product_qty=[0.5,1.0,1.5][(i+seed)%3],uom_reference_units=2.0 if i%4==0 else 1.0,
             rounding=[0.25,0.5,1.0][i%3],variant_required=[] if seq%3==2 else ['tone:red' if seq%3==0 else 'tone:blue'],
             no_variant_required=['finish:matte'] if i%7==4 else [])
        edges.extend([dict(source=bkey,target=key,type='HasLine'),dict(source=key,target=pkey,type='Component')])
    root=bom('bom:root','',kind='normal')
    for tone,i in [('red',0),('blue',1)]:
        p=product('root:'+tone,i);edges.append(dict(source=root,target=p,type='ForVariant'))
    shared=product('product:shared',1001)
    count=0
    def grow(parent,left):
        nonlocal count
        if left==0:
            line(parent,shared,0);line(parent,shared,1);return
        for j in range(3):
            i=count;count+=1;p=product('product:'+str(i).zfill(5),i);line(parent,p,j)
            if not products[p] or next(r for r in nodes if r['id']==p)['fields']['is_service']:continue
            child=bom('bom:'+p,p);edges.append(dict(source=p,target=child,type='HasBOM'));grow(child,left-1)
    grow(root,levels)
    # A reachable non-phantom BOM is a negative cache entry, never expanded.
    normal=product('product:normal',1002);line(root,normal,20)
    nb=bom('bom:normal',normal,kind='normal');edges.append(dict(source=normal,target=nb,type='HasBOM'));line(nb,shared,0)
    inactive=product('product:inactive',1003);line(root,inactive,21)
    ib=bom('bom:inactive',inactive,active=False);edges.append(dict(source=inactive,target=ib,type='HasBOM'));line(ib,shared,0)
    return dict(entry=root,nodes=nodes,edges=edges,metadata=dict(app='odoo_phantom_bom',scale=scale,seed=seed,
        fixture_kind='constructed_product_specific_phantom_BOM_not_production_data',configured_depth=levels,
        nodes=len(nodes),edges=len(edges),subset='one active product-specific phantom per product; same company/picking; positive binary-exact quantities and compatible UOM; no overrides',
        batching='BFS batched BOM/line/product reads, shared negative+positive cache before DFS'))


def operations():
    return [dict(op_id='red_variant',walker='OdooExplode',body=dict(variant_key='root:red',quantity=2.0,never_values=[])),
            dict(op_id='blue_variant',walker='OdooExplode',body=dict(variant_key='root:blue',quantity=2.0,never_values=[])),
            dict(op_id='red_with_no_variant',walker='OdooExplode',body=dict(variant_key='root:red',quantity=2.0,never_values=['finish:matte']))]
