"""Real PostgreSQL heterogeneous-region checks; isolated TEMP tables/ROLLBACK."""
import argparse
import json
import copy
import os
from pathlib import Path
from urllib.parse import urlsplit, unquote
from uuid import UUID
from jaclang.data.pgwire import PgWireConnection
from jaclang.runtime.ttg_visit_region_sql import compile_visit_templates
from jaclang.runtime.ttg_visit_region_rows import validate_visit_rows
from jaclang.runtime.ttg_templates import bind_template


def run(output):
    url = urlsplit(os.environ['JAC_DB_URL'])
    assert url.hostname in ('localhost', '127.0.0.1')
    c = PgWireConnection(user=unquote(url.username), password=unquote(url.password),
        host=url.hostname, port=url.port, database=url.path[1:], timeout=30,
        application_name='visit-region-SQL-proof')
    result = dict(passed=False, checks=[])
    cert = dict(source_type='A', conditional=True, dedup_fields=[], memo_fields={},
        self_inputs={'selected':'bool'}, primitive_fields={'A':{'key':'str'},'B':{'key':'str','active':'bool'}},
        handlers=[dict(source_type='A'),dict(source_type='B')],
        rules=[dict(rule_id=0, source_type='A', hops=[['AB','B',2]],
                    predicates=[['active','==',['input','selected'],'bool']], traversal=True),
               dict(rule_id=1, source_type='B', hops=[['BA','A',2]], predicates=[], traversal=True)],
        visits=[dict(rule_id=0),dict(rule_id=1)])
    cert = compile_visit_templates(cert)
    bindings = {name:dict(module='app',fields=fields) for name,fields in cert['primitive_fields'].items()}
    try:
        c.run('BEGIN')
        c.run("CREATE TEMP TABLE anchors(id uuid PRIMARY KEY,kind text,arch_type text,arch_module text,root_id uuid,src uuid,dst uuid,undirected boolean DEFAULT false,seq bigint,props jsonb DEFAULT '{}'::jsonb) ON COMMIT DROP")
        c.run('CREATE TEMP TABLE graph_types(type_name text,ancestor text) ON COMMIT DROP')
        for i in range(1,5):
            typ='A' if i%2 else 'B'
            props={'archetype':{'key':str(i), **({'active':True} if typ=='B' else {})}}
            c.run("INSERT INTO anchors(id,kind,arch_type,arch_module,root_id,props) VALUES(:id,'NodeAnchor',:typ,'app',:owner,CAST(:props AS jsonb))",
                  id=UUID(int=i),typ=typ,owner=UUID(int=900),props=json.dumps(props))
        for i in range(1,4):
            c.run("INSERT INTO anchors(id,kind,arch_type,src,dst,seq) VALUES(:id,'EdgeAnchor',:typ,:src,:dst,:seq)",
                  id=UUID(int=100+i),typ='AB' if i%2 else 'BA',src=UUID(int=i),dst=UUID(int=i+1),seq=i)
        for mode in ('open','gated'):
            for mean,expected in ((-1.0,4),(1.0,4),(.5,3),(0.0,1),(2.0,4)):
                values=dict(origin=UUID(int=1),row_limit=2049,max_depth=64,min_expected_visits=.2,
                            input_selected='true',module_0='app',module_1='app',mean_0=mean,mean_1=mean)
                if mode=='gated':values.update(actor_uuid=UUID(int=900),actor_text=str(UUID(int=900)))
                bound=bind_template(cert['templates'][mode],values)
                rows=c.run(bound.sql,**bound.params)
                groups,sources=validate_visit_rows(cert,rows,bindings,UUID(int=1),{'selected':True},2048)
                assert len(sources)==expected,(mode,mean,len(sources),expected)
                if expected<4:assert (UUID(int=expected+1),expected%2) not in groups
                result['checks'].append(dict(mode=mode,mean=mean,sources=len(sources),complete_paths=len(groups)))
            values['input_selected']='false'
            bound=bind_template(cert['templates'][mode],values)
            groups,sources=validate_visit_rows(cert,c.run(bound.sql,**bound.params),bindings,UUID(int=1),{'selected':False},2048)
            assert groups=={(UUID(int=1),0):()}
            result['checks'].append(dict(mode=mode,explicit_empty_filter=True))
        guarded=copy.deepcopy(cert)
        guarded['rules'].append(dict(rule_id=2,source_type='A',hops=[['AB','B',2]],predicates=[],traversal=False,
            source_guards=[['not_exists',0,['compare','==',['node','active'],['constant',True]]]]))
        guarded=compile_visit_templates(guarded)
        for selected in (True,False):
            values['input_selected']=json.dumps(selected)
            bound=bind_template(guarded['templates']['gated'],values)
            groups,sources=validate_visit_rows(guarded,c.run(bound.sql,**bound.params),bindings,UUID(int=1),{'selected':selected},2048)
            assert ((UUID(int=1),2) in groups)==(not selected)
            result['checks'].append(dict(not_exists_guard=True,selected=selected,rule_present=(UUID(int=1),2) in groups))
        # Two .25 contributions to the same successor sum to .5. Applying
        # the .3 cutoff to each edge, or taking MAX, would prune it wrongly.
        c.run("INSERT INTO anchors(id,kind,arch_type,arch_module,root_id,props) VALUES(:id,'NodeAnchor','B','app',:owner,CAST(:props AS jsonb))",
              id=UUID(int=5),owner=UUID(int=900),props=json.dumps({'archetype':{'key':'5','active':True}}))
        for eid,src,dst,typ in ((105,1,5,'AB'),(106,5,3,'BA')):
            c.run("INSERT INTO anchors(id,kind,arch_type,src,dst,seq) VALUES(:id,'EdgeAnchor',:typ,:src,:dst,:seq)",
                  id=UUID(int=eid),typ=typ,src=UUID(int=src),dst=UUID(int=dst),seq=eid)
        for mode in ('open','gated'):
            values.update(input_selected='true',mean_0=.5,mean_1=.5,min_expected_visits=.3)
            template=cert['templates'][mode]
            bound=bind_template(template,{slot[0]:values[slot[0]] for slot in template['slots']})
            groups,sources=validate_visit_rows(cert,c.run(bound.sql,**bound.params),bindings,UUID(int=1),{'selected':True},2048)
            assert set(sources)=={UUID(int=i) for i in (1,2,3,5)},sources
            result['checks'].append(dict(mode=mode,converging_expectations_summed=True,cutoff=.3,sources=len(sources)))
        result['passed']=True
    finally:
        c.run('ROLLBACK');c.close()
        result['rolled_back']=True
        output.write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path)
    run(p.parse_args().output)
