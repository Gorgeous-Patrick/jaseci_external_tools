"""Fixed domain catalog. App selection is independent of measured performance."""
from copy import deepcopy

# type -> (integer measure, boolean domain flag). The boolean controls admission
# on incoming typed edges; it does not change a node's identity or stored data.
CATALOG = {
 'watershed_reaches':dict(title='Watershed tributary survey',walker='FlowAudit',
   types={'Reach':('flow','open')},start='Reach',
   transitions={'Reach':[('Feeds','Reach')]},
   metrics=['flow_total','high_flow_count'],recursion='Reach -> Reach',
   business='Accumulate open tributary flow and count readings above a threshold.'),
 'assembly_bom':dict(title='Nested assembly material rollup',walker='MaterialRollup',
   types={'Part':('overhead','released'),'Material':('mass','available')},start='Part',
   transitions={'Part':[('Subassembly','Part'),('Consumes','Material')],'Material':[]},
   metrics=['assembly_overhead','material_mass','heavy_materials'],recursion='Part -> Part',
   business='Expand released subassemblies and aggregate available material mass separately from overhead.'),
 'escalation_org':dict(title='Delegated organization budget review',walker='BudgetReview',
   types={'Team':('allocation','approved'),'Staff':('salary','employed')},start='Team',
   transitions={'Team':[('Delegates','Team'),('Employs','Staff')],'Staff':[]},
   metrics=['approved_budget','payroll','high_salary_count'],recursion='Team -> Team',
   business='Follow delegated teams, retaining staff payroll and budget as different reductions.'),
 'curriculum_modules':dict(title='Recursive learning module audit',walker='LearningPath',
   types={'Module':('hours','published'),'Lesson':('minutes','released'),'Exercise':('points','enabled')},start='Module',
   transitions={'Module':[('Submodule','Module'),('Teaches','Lesson')],'Lesson':[('Practices','Exercise')],'Exercise':[]},
   metrics=['module_hours','lesson_minutes','exercise_points','hard_exercises'],recursion='Module -> Module',
   business='Traverse nested published modules, released lessons and enabled practice exercises.'),
 'clinical_rounds':dict(title='Nested clinical ward census',walker='CareCensus',
   types={'Clinic':('capacity','operational'),'Ward':('beds','accepting'),'Room':('capacity','open'),'Patient':('acuity','admitted'),'Test':('reading','valid')},start='Clinic',
   transitions={'Clinic':[('HasWard','Ward')],'Ward':[('Subward','Ward'),('HasRoom','Room')],'Room':[('Houses','Patient')],'Patient':[('HasTest','Test')],'Test':[]},
   metrics=['clinic_capacity','ward_beds','room_capacity','patient_acuity','test_readings','high_tests'],recursion='Ward -> Ward plus Clinic/Ward/Room/Patient/Test',
   business='Compute capacity, patient acuity and laboratory readings across nested wards.'),
 'supply_provenance':dict(title='Manufacturing batch provenance trace',walker='RecallTrace',
   types={'Batch':('units','released'),'Process':('energy','approved'),'Input':('volume','usable'),'Certificate':('score','valid')},start='Batch',
   transitions={'Batch':[('ProducedBy','Process'),('CertifiedBy','Certificate')],'Process':[('UsesInput','Input')],'Input':[('FromBatch','Batch')],'Certificate':[]},
   metrics=['batch_units','process_energy','input_volume','certificate_score','weak_certificates'],recursion='Batch -> Process -> Input -> Batch (acyclic instances)',
   business='Trace nested manufacturing inputs; units, energy, volume and certification remain distinct.'),
 'network_faults':dict(title='Inter-site network fault survey',walker='FaultSurvey',
   types={'Site':('power','online'),'Rack':('load','powered'),'Device':('risk','online'),'Link':('latency','up')},start='Site',
   transitions={'Site':[('HasRack','Rack')],'Rack':[('HasDevice','Device')],'Device':[('Uplink','Link')],'Link':[('Reaches','Site')]},
   metrics=['site_power','rack_load','device_risk','link_latency','high_risk_devices'],recursion='Site -> Rack -> Device -> Link -> Site (acyclic route)',
   business='Survey an inter-site route and side racks, counting high-risk devices and latency.'),
 'legal_evidence':dict(title='Appeal and cited evidence review',walker='EvidenceReview',
   types={'Case':('disputed','open'),'Hearing':('minutes','held'),'Exhibit':('weight','admissible'),'Citation':('authority','accepted')},start='Case',
   transitions={'Case':[('Schedules','Hearing')],'Hearing':[('Presents','Exhibit')],'Exhibit':[('SupportedBy','Citation')],'Citation':[('CitesCase','Case')]},
   metrics=['disputed_amount','hearing_minutes','evidence_weight','citation_authority','strong_exhibits'],recursion='Case -> Hearing -> Exhibit -> Citation -> Case (acyclic instances)',
   business='Follow cited cases and admitted exhibits, retaining separate evidence and hearing reductions.'),
 'energy_distribution':dict(title='Cascaded distribution load balance',walker='LoadBalance',
   types={'Substation':('capacity','energized'),'Feeder':('loss','closed'),'Meter':('demand','connected')},start='Substation',
   transitions={'Substation':[('FeedsLine','Feeder')],'Feeder':[('Supplies','Substation'),('Measures','Meter')],'Meter':[]},
   metrics=['installed_capacity','feeder_loss','meter_demand','high_demand_meters'],recursion='Substation -> Feeder -> Substation',
   business='Expand cascaded substations and sum feeder loss separately from customer demand.'),
 'incident_causality':dict(title='Incident action and checkpoint audit',walker='IncidentImpact',
   types={'Incident':('severity','active'),'Task':('effort','required'),'Checkpoint':('failures','applicable'),'Event':('minutes','confirmed')},start='Incident',
   transitions={'Incident':[('Requires','Task')],'Task':[('Subtask','Task'),('Checks','Checkpoint'),('Records','Event')],'Checkpoint':[('Corrective','Task')],'Event':[]},
   metrics=['incident_severity','task_effort','checkpoint_failures','event_minutes','expensive_tasks'],recursion='Task -> Task and Task -> Checkpoint -> Task',
   business='Follow required subtasks and corrective actions, with confirmed event-time reduction.'),
}


def catalog():
    return [dict(app=key,**deepcopy(value)) for key,value in CATALOG.items()]


def operations(app):
    row=CATALOG[app]
    return [dict(op_id=f'{app}-threshold-{threshold}',walker=row['walker'],body={'threshold':threshold})
            for threshold in (10,25,50)]
