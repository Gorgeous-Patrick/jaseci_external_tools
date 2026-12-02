"""Deterministic domain-specific graph builders; no Jac/runtime/DB dependency."""
from .catalog import CATALOG

SIZES = {
 'watershed_reaches':{'moderate':6,'larger':9},
 'assembly_bom':{'moderate':3,'larger':5},
 'escalation_org':{'moderate':16,'larger':48},
 'curriculum_modules':{'moderate':4,'larger':6},
 'clinical_rounds':{'moderate':6,'larger':16},
 'supply_provenance':{'moderate':4,'larger':7},
 'network_faults':{'moderate':8,'larger':24},
 'legal_evidence':{'moderate':3,'larger':6},
 'energy_distribution':{'moderate':4,'larger':6},
 'incident_causality':{'moderate':10,'larger':32},
}


class Graph:
    def __init__(self,app,scale,seed):
        self.app=app;self.scale=scale;self.seed=seed;self.nodes=[];self.edges=[]
        self.by_key={};self.counts={}

    def node(self,kind,parent=None,edge=None,keep=False):
        index=self.counts.get(kind,0);self.counts[kind]=index+1
        key=f'{kind.lower()}:{index:05d}'
        measure,flag=CATALOG[self.app]['types'][kind]
        fields=dict(key=key,level=1 if parent is None else self.by_key[parent]['fields']['level']+1)
        fields[measure]=(len(self.nodes)*17+self.seed*3)%97+1
        fields[flag]=True if keep else (index+self.seed)%7!=3
        row=dict(id=key,type=kind,fields=fields);self.nodes.append(row);self.by_key[key]=row
        if parent is not None:self.edges.append(dict(source=parent,target=key,type=edge))
        return key


def watershed(g,n):
    root=g.node('Reach',keep=True)
    def grow(parent,left):
        if not left:return
        for branch in range(2):
            child=g.node('Reach',parent,'Feeds',keep=branch==0)
            grow(child,left-1)
    grow(root,n);return root


def assembly(g,n):
    root=g.node('Part',keep=True)
    def grow(parent,left):
        if left:
            for branch in range(3):
                child=g.node('Part',parent,'Subassembly',keep=branch==0)
                grow(child,left-1)
        else:
            for branch in range(2):g.node('Material',parent,'Consumes',keep=branch==0)
    grow(root,n);return root


def organization(g,n):
    root=g.node('Team',keep=True);parent=root
    for level in range(n):
        for i in range(3):g.node('Staff',parent,'Employs',keep=i==0)
        # Closed side team has live staff: traversal must prune the branch.
        if level%3==0:
            side=g.node('Team',parent,'Delegates')
            g.by_key[side]['fields']['approved']=False
            g.node('Staff',side,'Employs',keep=True)
        if level+1<n:parent=g.node('Team',parent,'Delegates',keep=True)
    return root


def curriculum(g,n):
    root=g.node('Module',keep=True)
    def grow(parent,left):
        if left:
            for branch in range(2):
                child=g.node('Module',parent,'Submodule',keep=branch==0)
                grow(child,left-1)
        for branch in range(2):
            lesson=g.node('Lesson',parent,'Teaches',keep=branch==0)
            for i in range(3):g.node('Exercise',lesson,'Practices',keep=i==0)
    grow(root,n);return root


def clinical(g,n):
    root=g.node('Clinic',keep=True);ward=g.node('Ward',root,'HasWard',keep=True)
    for level in range(n):
        for r in range(2):
            room=g.node('Room',ward,'HasRoom',keep=r==0)
            for p in range(3):
                patient=g.node('Patient',room,'Houses',keep=p==0)
                for t in range(2):g.node('Test',patient,'HasTest',keep=t==0)
        if level+1<n:ward=g.node('Ward',ward,'Subward',keep=True)
    return root


def supply(g,n):
    root=g.node('Batch',keep=True)
    def grow(batch,left):
        g.node('Certificate',batch,'CertifiedBy',keep=True)
        if not left:return
        process=g.node('Process',batch,'ProducedBy',keep=True)
        item=g.node('Input',process,'UsesInput',keep=True)
        for branch in range(2):
            child=g.node('Batch',item,'FromBatch',keep=branch==0)
            grow(child,left-1)
    grow(root,n);return root


def network(g,n):
    root=g.node('Site',keep=True);site=root
    for level in range(n):
        next_parent=None
        for r in range(2):
            rack=g.node('Rack',site,'HasRack',keep=r==0)
            for d in range(2):
                device=g.node('Device',rack,'HasDevice',keep=d==0)
                link=g.node('Link',device,'Uplink',keep=d==0)
                if r==d==0:next_parent=link
        if level+1<n:site=g.node('Site',next_parent,'Reaches',keep=True)
    return root


def legal(g,n):
    root=g.node('Case',keep=True)
    def grow(case,left):
        hearing=g.node('Hearing',case,'Schedules',keep=True)
        for e in range(2):
            exhibit=g.node('Exhibit',hearing,'Presents',keep=e==0)
            if case==root and e==1:g.by_key[exhibit]['fields']['admissible']=False
            cite=g.node('Citation',exhibit,'SupportedBy',keep=True)
            if left:
                other=g.node('Case',cite,'CitesCase',keep=e==0)
                grow(other,left-1)
    grow(root,n);return root


def energy(g,n):
    root=g.node('Substation',keep=True)
    def grow(station,left):
        for branch in range(2):
            feeder=g.node('Feeder',station,'FeedsLine',keep=branch==0)
            for i in range(2):g.node('Meter',feeder,'Measures',keep=i==0)
            if left:
                child=g.node('Substation',feeder,'Supplies',keep=True)
                grow(child,left-1)
    grow(root,n);return root


def incident(g,n):
    root=g.node('Incident',keep=True);task=g.node('Task',root,'Requires',keep=True)
    for level in range(n):
        event=g.node('Event',task,'Records',keep=True)
        checkpoint=g.node('Checkpoint',task,'Checks',keep=True)
        correction=g.node('Task',checkpoint,'Corrective',keep=True)
        g.node('Event',correction,'Records',keep=True)
        if level%3==0:
            side=g.node('Task',task,'Subtask')
            g.by_key[side]['fields']['required']=False
            g.node('Event',side,'Records',keep=True)
        if level+1<n:task=g.node('Task',task,'Subtask',keep=True)
    return root


BUILDERS=dict(watershed_reaches=watershed,assembly_bom=assembly,
 escalation_org=organization,curriculum_modules=curriculum,clinical_rounds=clinical,
 supply_provenance=supply,network_faults=network,legal_evidence=legal,
 energy_distribution=energy,incident_causality=incident)


def make_fixture(app,scale='moderate',seed=42):
    if type(seed)is not int:raise TypeError('seed must be an integer')
    if scale not in ('moderate','larger'):raise ValueError('Unknown fixed scale')
    graph=Graph(app,scale,seed)
    entry=BUILDERS[app](graph,SIZES[app][scale])
    return dict(app=app,scale=scale,seed=seed,nodes=graph.nodes,edges=graph.edges,
                entry=entry,metadata=dict(initial_nodes=len(graph.nodes),initial_edges=len(graph.edges),
                parameter=SIZES[app][scale],type_counts=graph.counts,
                graph_kind='directed ordered rooted tree; heterogeneous type recurrence is not an instance cycle',
                mutation='Read-only business operations; fixture setup excluded'))
