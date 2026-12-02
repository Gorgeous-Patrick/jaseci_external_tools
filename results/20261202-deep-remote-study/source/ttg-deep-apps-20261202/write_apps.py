"""Materialize reviewed domain declarations into NEW Jac files only.

Oracle does not import this generator. Resulting server.jac files are runnable
application sources, not runtime-generated code inside measured execution.
"""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'jaseci_external_tools'))
from deep_visit_suite.catalog import CATALOG

UPDATES={
 'watershed_reaches':{'Reach':['flow_total += here.flow','if here.flow > self.threshold { self.high_flow_count += 1; }']},
 'assembly_bom':{'Part':['assembly_overhead += here.overhead'],'Material':['material_mass += here.mass','if here.mass > self.threshold { self.heavy_materials += 1; }']},
 'escalation_org':{'Team':['approved_budget += here.allocation'],'Staff':['payroll += here.salary','if here.salary > self.threshold { self.high_salary_count += 1; }']},
 'curriculum_modules':{'Module':['module_hours += here.hours'],'Lesson':['lesson_minutes += here.minutes'],'Exercise':['exercise_points += here.points','if here.points > self.threshold { self.hard_exercises += 1; }']},
 'clinical_rounds':{'Clinic':['clinic_capacity += here.capacity'],'Ward':['ward_beds += here.beds'],'Room':['room_capacity += here.capacity'],'Patient':['patient_acuity += here.acuity'],'Test':['test_readings += here.reading','if here.reading > self.threshold { self.high_tests += 1; }']},
 'supply_provenance':{'Batch':['batch_units += here.units'],'Process':['process_energy += here.energy'],'Input':['input_volume += here.volume'],'Certificate':['certificate_score += here.score','if here.score < self.threshold { self.weak_certificates += 1; }']},
 'network_faults':{'Site':['site_power += here.power'],'Rack':['rack_load += here.load'],'Device':['device_risk += here.risk','if here.risk > self.threshold { self.high_risk_devices += 1; }'],'Link':['link_latency += here.latency']},
 'legal_evidence':{'Case':['disputed_amount += here.disputed'],'Hearing':['hearing_minutes += here.minutes'],'Exhibit':['evidence_weight += here.weight','if here.weight > self.threshold { self.strong_exhibits += 1; }'],'Citation':['citation_authority += here.authority']},
 'energy_distribution':{'Substation':['installed_capacity += here.capacity'],'Feeder':['feeder_loss += here.loss'],'Meter':['meter_demand += here.demand','if here.demand > self.threshold { self.high_demand_meters += 1; }']},
 'incident_causality':{'Incident':['incident_severity += here.severity'],'Task':['task_effort += here.effort','if here.effort > self.threshold { self.expensive_tasks += 1; }'],'Checkpoint':['checkpoint_failures += here.failures'],'Event':['event_minutes += here.minutes']},
}


def source(app,cfg):
    lines=['"""'+cfg['title']+'. '+cfg['business']+'"""']
    for kind,(measure,flag) in cfg['types'].items():
        declared='`flow' if measure=='flow' else measure
        lines.extend([f'node {kind} {{',f'    has key: str, level: int, {declared}: int, {flag}: bool;','}'])
    edges=list(dict.fromkeys(e for routes in cfg['transitions'].values()for e,t in routes))
    lines.extend('edge '+e+' {}' for e in edges)
    lines.extend(['',f'walker {cfg["walker"]} {{','    has threshold: int = 25,',
                  '        trace: list[dict] = [],','        max_depth: int = 0,'])
    lines.extend('        '+name+': int = 0'+(';' if i==len(cfg['metrics'])-1 else ',')
                 for i,name in enumerate(cfg['metrics']))
    start=cfg['start'];flag=cfg['types'][start][1]
    lines.extend(['', '    can start with Root entry {',f'        visit [-->[?:{start}, {flag}==True]];','    }'])
    for kind in cfg['types']:
        handler='`'+kind.lower() if kind.lower() in ('test','case') else kind.lower()
        lines.extend(['',f'    can {handler} with {kind} entry {{',
          f'        self.trace.append({{"key": here.key, "handler": "{kind.lower()}", "level": here.level}});',
          '        self.max_depth = max(self.max_depth, here.level);'])
        for update in UPDATES[app][kind]:
            update=update.replace('here.flow','here.`flow')
            lines.append('        '+(update if update.startswith('if ') else 'self.'+update+';'))
        for edge,target in cfg['transitions'].get(kind,[]):
            flag=cfg['types'][target][1]
            lines.append(f'        visit [->:{edge}:->[?:{target}, {flag}==True]];')
        lines.append('    }')
    metrics=', '.join('"'+name+'": self.'+name for name in cfg['metrics'])
    lines.extend(['','    can finish with Root exit {',
      '        report {"trace": self.trace, "visited": len(self.trace), "max_depth": self.max_depth,',
      '                "metrics": {'+metrics+'}};','    }','}','',
      'import from native_seed { import_graph, inspect_graph }','walker SuiteRoot {',
      '    can identify with Root entry { report jid(root); }','}',
      'walker SuiteImport {','    has roots: dict;','    can load with Root entry {',
      '        report import_graph({'+', '.join('"'+k+'": '+k for k in cfg['types'])+'},',
      '                            {'+', '.join('"'+e+'": '+e for e in edges)+'}, self.roots);',
      '    }','}','walker SuiteInspect {','    has mapping: dict;',
      '    can inspect with Root entry { report inspect_graph(self.mapping); }','}',''])
    return '\n'.join(lines)


if __name__=='__main__':
    for app,cfg in CATALOG.items():
        directory=ROOT/'jaseci_external_tools/deep_visit_suite/apps'/app
        directory.mkdir(parents=True,exist_ok=True)
        (directory/'server.jac').write_text(source(app,cfg))
