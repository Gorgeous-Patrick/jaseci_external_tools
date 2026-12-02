"""Independent relational-table to expected FK graph projection for TPC-H."""
import importlib.util
from pathlib import Path
import re
import sqlite3
from .app.state_keys import edge_sort,root_edge

HERE=Path(__file__).resolve().parent


def expected_state(fixture):
    spec=importlib.util.spec_from_file_location('pinned_sql_schema',HERE/'oracle/generate_answers.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.DATA_DIR=Path(fixture)/'tables'
    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
    try:
        for table,(ddl,filename,columns) in module.SCHEMA.items():
            db.execute(ddl);module.load_tbl(db,table,filename,columns)
        types={'region':'Region','nation':'Nation','part':'Part','supplier':'Supplier','partsupp':'PartSupp','customer':'Customer','orders':'Order','lineitem':'LineItem'}
        keys={'region':['r_regionkey'],'nation':['n_nationkey'],'part':['p_partkey'],'supplier':['s_suppkey'],'partsupp':['ps_partkey','ps_suppkey'],'customer':['c_custkey'],'orders':['o_orderkey'],'lineitem':['l_orderkey','l_linenumber']}
        model=(HERE/'app/models.jac').read_text();fields={kind:set(re.findall(r'(\w+):',body)) for kind,body in re.findall(r'node (\w+) \{(.*?)\n\}',model,re.S)}
        nodes=[];edges=[]
        def identity(table,row):return table+':'+':'.join(str(row[key]) for key in keys[table])
        relations=[('region','nation','r_regionkey','n_regionkey','region_has_nation'),('nation','supplier','n_nationkey','s_nationkey','nation_has_supplier'),('nation','customer','n_nationkey','c_nationkey','nation_has_customer'),('part','partsupp','p_partkey','ps_partkey','part_supplied_by'),('supplier','partsupp','s_suppkey','ps_suppkey','supplier_supplies'),('customer','orders','c_custkey','o_custkey','customer_ordered'),('orders','lineitem','o_orderkey','l_orderkey','order_has_lineitem')]
        for table,kind in types.items():
            for row in db.execute('SELECT * FROM '+table):nodes.append(dict(id=identity(table,row),type=kind,fields={key:row[key] for key in fields[kind]}))
        for src,dst,pk,fk,kind in relations:
            for row in db.execute(f'SELECT a.*,b.* FROM {src} a JOIN {dst} b ON a.{pk}=b.{fk}'):
                edges.append(dict(source=identity(src,row),target=identity(dst,row),type=kind,undirected=False))
        for row in db.execute('SELECT * FROM lineitem l JOIN partsupp ps ON l.l_partkey=ps.ps_partkey AND l.l_suppkey=ps.ps_suppkey'):
            edges.append(dict(source=identity('lineitem',row),target=identity('partsupp',row),type='lineitem_partsupp',undirected=False))
        roots=[root_edge('primary',row['id']) for row in nodes if row['type'] in {'Region','Part'}]
        return dict(nodes=sorted(nodes,key=lambda row:row['id']),edges=sorted(edges,key=edge_sort),root_edges=sorted(roots,key=edge_sort))
    finally:db.close()
