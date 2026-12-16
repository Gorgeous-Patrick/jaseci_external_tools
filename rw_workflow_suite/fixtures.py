"""Independent before/after oracles for new R/W variants; no Jac imports."""
from copy import deepcopy
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def _load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

JDRIVE=_load('_rw_jdrive_fixture',ROOT/'reproduction/ttg-sqlblock-performance-20261203/jdrive_fixture.py')
FGA=_load('_rw_fga_fixture',ROOT/'jaseci_external_tools/conditional_business_suite/openfga_check/fixtures.py')
FGA_ORACLE=_load('_rw_fga_oracle',ROOT/'jaseci_external_tools/conditional_business_suite/openfga_check/oracle.py')

def specification(app):
    if app=='jdrive_rw':
        fixture=JDRIVE.jdrive_fixture(42)
        return dict(app=app,fixture=fixture,start_key='folder:0',target_key='folder:1',
            field='trashed',before=False,after=True,walker='FolderTrashWorkflow',
            arguments={'new_trashed':True},node_types=['Folder'],edge_types=['Contains'])
    if app=='openfga_rw':
        fixture=FGA.make_fixture('moderate',42)
        return dict(app=app,fixture=fixture,start_key='obj:0',target_key='grant:obj:62:bob',
            field='expires',before=200,after=50,walker='GrantValidityWorkflow',
            arguments={'new_expires':50,'user':'bob','now':100,'max_depth':32},
            node_types=['PermissionObject','DirectGrant','UsersetTuple'],
            edge_types=['HasGrant','HasUserset','TupleTarget','SuiteEntry'])
    raise ValueError(app)

def changed_fixture(spec,value):
    fixture=deepcopy(spec['fixture']);found=[]
    for node in fixture['nodes']:
        if node['id']==spec['target_key']:
            found.append(node);node['fields'][spec['field']]=value
    assert len(found)==1
    return fixture

def expected(spec,mapping,*,before=None,after=None):
    old=spec['before'] if before is None else before
    new=spec['after'] if after is None else after
    def read(value):
        fixture=changed_fixture(spec,value)
        if spec['app']=='jdrive_rw':
            return JDRIVE.jdrive_expected(fixture,mapping)['reports'][0]['entries']
        operation=dict(target_key=spec['start_key'],body=dict(user='bob',now=100))
        return FGA_ORACLE.reference(fixture,operation)
    return dict(before=read(old),after=read(new),target_id=mapping[spec['target_key']],old_value=old,new_value=new)

def expected_nodes(spec,*,after):
    value=spec['after'] if after else spec['before']
    return {n['id']:dict(type=n['type'],fields=n['fields']) for n in changed_fixture(spec,value)['nodes']}
