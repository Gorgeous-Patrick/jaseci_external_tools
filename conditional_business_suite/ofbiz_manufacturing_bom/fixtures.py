"""Constructed BOM DAGs. No Jac/runtime imports or result-derived branch flags."""
SIZES={'moderate':3,'larger':5}

def make_fixture(scale='moderate',seed=42):
    depth=SIZES[scale];nodes=[];edges=[];products={};assocs=[]
    def node(kind,key,**fields):
        nodes.append(dict(id=key,type=kind,fields=dict(key=key,**fields)));return key
    def product(key,index):
        products[key]=node('Product',key,product_type='WIP' if index%5==0 else 'FINISHED_GOOD',is_virtual=False)
        if index%4!=3:
            pf=node('ProductFacility','facility:'+key,facility_id='F'+str(index%3),
                minimum_stock=None if index%4==1 else 0.0,
                reorder_quantity=None if index%4==2 else 0.0)
            edges.append(dict(source=key,target=pf,type='HasFacility'))
        return key
    root=product('product:root',1)
    count=1
    def assoc(parent,child,seq,start=-1000000,end=1000000,kind='MANUF_COMPONENT',scrap=0.0):
        key='assoc:'+str(len(assocs)).zfill(5)
        row=dict(key=key,to_key=child,assoc_type=kind,sequence=seq,from_tick=start,thru_tick=end,
                 quantity=[0.5,1.0,2.0][(len(assocs)+seed)%3],scrap_percent=scrap)
        assocs.append(row);node('ProductAssoc',key,**{k:v for k,v in row.items() if k!='key'})
        edges.extend([dict(source=parent,target=key,type='HasAssoc'),dict(source=key,target=child,type='Component')])
    def grow(parent,left):
        nonlocal count
        if left==0:return
        for branch in range(3):
            key='product:'+str(count).zfill(5);index=count;count+=1;product(key,index)
            assoc(parent,key,branch,scrap=[None,25.0,-25.0][branch])
            grow(key,left-1)
    grow(root,depth)
    shared=product('product:shared',1001)
    # Repeated component occurrences are distinct output rows, not global DISTINCT.
    for parent in list(products)[1:5]:assoc(parent,shared,9)
    boundary=product('product:boundary',1002);assoc(root,boundary,7,start=100)
    expired=product('product:expired',1003);assoc(root,expired,8,end=100)
    other=product('product:other',1005);assoc(root,other,10,kind='PACKAGING_COMPONENT')
    # Complete ZERO targets stop an ordinary component; WIP overrides targets.
    zero=product('product:zero',1004);assoc(root,zero,11)
    wip=product('product:wip',1000);assoc(root,wip,12)
    assoc(wip,shared,0,scrap=100.0)  # out-of-range scrap ignored, not100% addition.
    return dict(entry=root,nodes=nodes,edges=edges,metadata=dict(app='ofbiz_manufacturing_bom',scale=scale,seed=seed,
        fixture_kind='constructed_nonvirtual_DAG_not_production_data',configured_depth=depth,
        nodes=len(nodes),edges=len(edges),time_domain='integer ticks; absent bounds normalized to +/-1000000',
        subset='nonvirtual; no substitution/configurator/custom estimate service; complete numeric quantities'))


def operations():
    return [dict(op_id=name,walker='OfbizExplode',body=dict(as_of=t,quantity=2.0,assoc_type='MANUF_COMPONENT'))
            for name,t in [('before_boundary',99),('at_boundary',100),('after_boundary',101)]]
