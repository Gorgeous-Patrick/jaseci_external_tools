"""Independent Python graph traversal and business reductions (no Jac imports).

This reads fixture records, never native walker result fields, SQL, TTG plans or
the Jac code generator. Domain transitions are stated independently here.
"""
from collections import Counter,defaultdict,deque

ROUTES={
 'watershed_reaches':{'Reach':[('Feeds','Reach','open')]},
 'assembly_bom':{'Part':[('Subassembly','Part','released'),('Consumes','Material','available')]},
 'escalation_org':{'Team':[('Delegates','Team','approved'),('Employs','Staff','employed')]},
 'curriculum_modules':{'Module':[('Submodule','Module','published'),('Teaches','Lesson','released')],'Lesson':[('Practices','Exercise','enabled')]},
 'clinical_rounds':{'Clinic':[('HasWard','Ward','accepting')],'Ward':[('Subward','Ward','accepting'),('HasRoom','Room','open')],'Room':[('Houses','Patient','admitted')],'Patient':[('HasTest','Test','valid')]},
 'supply_provenance':{'Batch':[('ProducedBy','Process','approved'),('CertifiedBy','Certificate','valid')],'Process':[('UsesInput','Input','usable')],'Input':[('FromBatch','Batch','released')]},
 'network_faults':{'Site':[('HasRack','Rack','powered')],'Rack':[('HasDevice','Device','online')],'Device':[('Uplink','Link','up')],'Link':[('Reaches','Site','online')]},
 'legal_evidence':{'Case':[('Schedules','Hearing','held')],'Hearing':[('Presents','Exhibit','admissible')],'Exhibit':[('SupportedBy','Citation','accepted')],'Citation':[('CitesCase','Case','open')]},
 'energy_distribution':{'Substation':[('FeedsLine','Feeder','closed')],'Feeder':[('Supplies','Substation','energized'),('Measures','Meter','connected')]},
 'incident_causality':{'Incident':[('Requires','Task','required')],'Task':[('Subtask','Task','required'),('Checks','Checkpoint','applicable'),('Records','Event','confirmed')],'Checkpoint':[('Corrective','Task','required')]},
}
START_FLAGS={'watershed_reaches':'open','assembly_bom':'released','escalation_org':'approved',
 'curriculum_modules':'published','clinical_rounds':'operational','supply_provenance':'released',
 'network_faults':'online','legal_evidence':'open','energy_distribution':'energized','incident_causality':'active'}
METRICS={
 'watershed_reaches':['flow_total','high_flow_count'],
 'assembly_bom':['assembly_overhead','material_mass','heavy_materials'],
 'escalation_org':['approved_budget','payroll','high_salary_count'],
 'curriculum_modules':['module_hours','lesson_minutes','exercise_points','hard_exercises'],
 'clinical_rounds':['clinic_capacity','ward_beds','room_capacity','patient_acuity','test_readings','high_tests'],
 'supply_provenance':['batch_units','process_energy','input_volume','certificate_score','weak_certificates'],
 'network_faults':['site_power','rack_load','device_risk','link_latency','high_risk_devices'],
 'legal_evidence':['disputed_amount','hearing_minutes','evidence_weight','citation_authority','strong_exhibits'],
 'energy_distribution':['installed_capacity','feeder_loss','meter_demand','high_demand_meters'],
 'incident_causality':['incident_severity','task_effort','checkpoint_failures','event_minutes','expensive_tasks'],
}


def reduce(app,kind,f,m,t):
    if app=='watershed_reaches':
        m['flow_total']+=f['flow'];m['high_flow_count']+=int(f['flow']>t)
    elif app=='assembly_bom':
        if kind=='Part':m['assembly_overhead']+=f['overhead']
        else:m['material_mass']+=f['mass'];m['heavy_materials']+=int(f['mass']>t)
    elif app=='escalation_org':
        if kind=='Team':m['approved_budget']+=f['allocation']
        else:m['payroll']+=f['salary'];m['high_salary_count']+=int(f['salary']>t)
    elif app=='curriculum_modules':
        if kind=='Module':m['module_hours']+=f['hours']
        elif kind=='Lesson':m['lesson_minutes']+=f['minutes']
        else:m['exercise_points']+=f['points'];m['hard_exercises']+=int(f['points']>t)
    elif app=='clinical_rounds':
        if kind=='Clinic':m['clinic_capacity']+=f['capacity']
        elif kind=='Ward':m['ward_beds']+=f['beds']
        elif kind=='Room':m['room_capacity']+=f['capacity']
        elif kind=='Patient':m['patient_acuity']+=f['acuity']
        else:m['test_readings']+=f['reading'];m['high_tests']+=int(f['reading']>t)
    elif app=='supply_provenance':
        if kind=='Batch':m['batch_units']+=f['units']
        elif kind=='Process':m['process_energy']+=f['energy']
        elif kind=='Input':m['input_volume']+=f['volume']
        else:m['certificate_score']+=f['score'];m['weak_certificates']+=int(f['score']<t)
    elif app=='network_faults':
        if kind=='Site':m['site_power']+=f['power']
        elif kind=='Rack':m['rack_load']+=f['load']
        elif kind=='Device':m['device_risk']+=f['risk'];m['high_risk_devices']+=int(f['risk']>t)
        else:m['link_latency']+=f['latency']
    elif app=='legal_evidence':
        if kind=='Case':m['disputed_amount']+=f['disputed']
        elif kind=='Hearing':m['hearing_minutes']+=f['minutes']
        elif kind=='Exhibit':m['evidence_weight']+=f['weight'];m['strong_exhibits']+=int(f['weight']>t)
        else:m['citation_authority']+=f['authority']
    elif app=='energy_distribution':
        if kind=='Substation':m['installed_capacity']+=f['capacity']
        elif kind=='Feeder':m['feeder_loss']+=f['loss']
        else:m['meter_demand']+=f['demand'];m['high_demand_meters']+=int(f['demand']>t)
    elif app=='incident_causality':
        if kind=='Incident':m['incident_severity']+=f['severity']
        elif kind=='Task':m['task_effort']+=f['effort'];m['expensive_tasks']+=int(f['effort']>t)
        elif kind=='Checkpoint':m['checkpoint_failures']+=f['failures']
        else:m['event_minutes']+=f['minutes']
    else:raise KeyError(app)


def walk(fixture):
    app=fixture['app'];nodes={n['id']:n for n in fixture['nodes']};adj=defaultdict(list)
    for e in fixture['edges']:adj[e['source']].append(e)
    entry=fixture['entry'];queue=deque()
    if nodes[entry]['fields'][START_FLAGS[app]]:queue.append((entry,1,[]))
    seen=set();result=[]
    while queue:
        key,depth,path=queue.popleft()
        if key in seen:raise AssertionError('Fixed fixtures must have one unique path per domain node')
        seen.add(key);n=nodes[key];result.append((n,depth,path+[key]))
        for edge_type,target_type,flag in ROUTES[app].get(n['type'],[]):
            for e in adj[key]:
                child=nodes[e['target']]
                if e['type']==edge_type and child['type']==target_type and child['fields'][flag]:
                    queue.append((child['id'],depth+1,path+[key]))
    return result


def reference(fixture,operation):
    threshold=operation['body']['threshold'];metrics={k:0 for k in METRICS[fixture['app']]}
    trace=[];maximum=0
    for node,depth,path in walk(fixture):
        assert node['fields']['level']==depth
        trace.append(dict(key=node['id'],handler=node['type'].lower(),level=depth))
        reduce(fixture['app'],node['type'],node['fields'],metrics,threshold);maximum=max(maximum,depth)
    return dict(trace=trace,visited=len(trace),max_depth=maximum,metrics=metrics)


def depth_evidence(fixture,actual_report=None):
    visited=walk(fixture);deep=max(visited,key=lambda r:r[1]) if visited else None
    if actual_report is not None:
        expected=[dict(key=n['id'],handler=n['type'].lower(),level=d)for n,d,p in visited]
        assert actual_report['trace']==expected,'Actual native visit/handler FIFO trace differs'
        assert actual_report['max_depth']==(deep[1] if deep else 0)
    nodes={n['id']:n for n in fixture['nodes']}
    return dict(initial_nodes=len(nodes),initial_edges=len(fixture['edges']),
        traversed_nodes=len(visited),max_traversed_depth=deep[1] if deep else 0,
        witness_path=deep[2] if deep else [],
        witness_handler_chain=[nodes[k]['type'].lower()for k in deep[2]] if deep else [],
        visited_type_counts=dict(Counter(n['type']for n,d,p in visited)),
        pruned_nodes=len(nodes)-len(visited),
        evidence_kind='actual native trace checked against independent graph paths' if actual_report is not None else 'fixture/oracle expectation only; native evidence pending')


def validate_fixture(fixture):
    nodes={n['id']:n for n in fixture['nodes']};assert len(nodes)==len(fixture['nodes'])
    parents=Counter()
    for edge in fixture['edges']:
        assert edge['source']in nodes and edge['target']in nodes
        parents[edge['target']]+=1
        assert parents[edge['target']]==1,'Shared/cyclic/duplicate-edge fixture not in fixed contract'
        assert nodes[edge['target']]['fields']['level']==nodes[edge['source']]['fields']['level']+1
    assert parents[fixture['entry']]==0
    assert len(fixture['edges'])==len(nodes)-1
    evidence=depth_evidence(fixture)
    assert evidence['max_traversed_depth']>=5
    assert evidence['pruned_nodes']>0
    return evidence
