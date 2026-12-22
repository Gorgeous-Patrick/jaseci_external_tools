"""Build inputs only from this run, invoke unmodified style snapshots in a new directory."""
import csv,json,shutil,sys,statistics
from pathlib import Path
from collections import Counter
from statistics import mean
Z=Path(__file__).resolve().parent
sys.path.insert(0,str(Z/'style'))
import plot_read_grouping as g,plot_prefetch_utilization as u,plot_e2e as e,plot_current_results as c
import plot_database_exchanges as ex,plot_large_db_time as db,plot_merged21 as both
from matplotlib import pyplot as plt

def rows(f):
    with f.open() as stream:return list(csv.DictReader(stream))
def save(f,data):
    with f.open('x',newline='') as stream:
        out=csv.DictWriter(stream,fieldnames=list(data[0]),lineterminator='\n')
        out.writeheader();out.writerows(data)
def stats(points):
    good=[p for p in points if p is not None]
    assert len(points)==3
    return dict(process_values=points,defined_processes=len(good),mean=mean(good) if good else None,
                min=min(good) if good else None,max=max(good) if good else None)
def main(src,dest):
    dest.mkdir()
    c.ROOT=dest
    out=dest/'figures';out.mkdir()
    ev=dest/'evidence';ev.mkdir()
    graph=ev/'current-large-db/graph-counts';graph.mkdir(parents=True)
    apps=list(g.ABBREVIATIONS)
    workloads=rows(src.parent/'workloads.csv')
    names={r['app']:r['label'] for r in workloads}
    assert set(apps)==set(names)
    a=rows(src/'e2e.csv')
    data=[dict(app=r['app'],case_id=r['case_id'],label=names[r['app']],mode=r['mode'],stage='main',phase='evaluation',
          n_processes=3,mean_ms=float(r['e2e_ms']),min_process_ms=float(r['min_ms']),max_process_ms=float(r['max_ms'])) for r in a]
    (ev/'current-e2e-performance.json').write_text(json.dumps(data,indent=1))
    c.plot_current_e2e(e,{r['case_id']:r['label'] for r in data},out)
    shutil.copyfile(src/'graph/graph-counts.csv',graph/'graph-counts.csv')
    g.plot(ev,out)
    pred={r['app']:r for r in rows(src/'prediction.csv')}
    save(ev/'current-count-prediction-summary.csv',[pred[a] for a in apps if a in pred])
    c.plot_count_error(out)
    procs=rows(src/'exchanges-process.csv')
    arms=[*ex.ARMS,'jac-adaptive-one-wait']
    cats=[*ex.CATEGORIES,'write']
    data=dict(schema='visitweave-large-db-fig7-six-position-v1',apps=apps,arms=arms,categories=cats,unknown_sql=[],rows=[])
    for r in rows(src/'exchanges.csv'):
        q=[float(p['ready_messages']) for p in procs if (p['app'],p['arm'])==(r['app'],r['arm'])]
        arm='sequelize' if r['arm']=='sequelize_original' else r['arm']
        data['rows'].append(dict(app=r['app'],arm=arm,status=r['status'],n_processes=len(q),process_totals=q,
              ready_messages=float(r['ready_messages']) if q else None,minimum=min(q) if q else None,maximum=max(q) if q else None,
              **{k:float(r[k]) if q else None for k in cats}))
    ex.validate_large_db(data)
    (ev/'exchanges.json').write_text(json.dumps(data,indent=1))
    ex.plot(data,out)
    other=out/'all21';other.mkdir()
    ex.plot(dict(data,schema='all-workloads'),other)
    source=rows(src/'dbtime-process.csv');table=[];full=[]
    for app in db.APPS:
        for arm in db.ARMS:
            rr=[r for r in source if (r['app'],r['arm'])==(app,arm)]
            metrics={}
            for k,name in [('protocol_union_ms','all_protocol_union_ms'),('server_ms','server_processing_sum_ms')]:
                d=stats([float(r[k]) for r in rr]);metrics[name]=d
                table.append(dict(app=app,arm=arm,phase='evaluation',metric=name,process_points=json.dumps(d['process_values']),
                             available_processes=3,mean=d['mean'],min=d['min'],max=d['max']))
            full.append(dict(app=app,case_id=app,arm=arm,status='measured',expected_processes=3,metrics=metrics))
    save(ev/'current-database-time.csv',table)
    db.plot(ev/'current-database-time.csv',out)
    both.render_database(dict(rows=full),out,plt)
    modes=dict(zip(db.ARMS.keys(),['js','reformulator','off','base','adaptive','adaptive-one']))
    data=[];srcrows=rows(src/'usage-eval-workflows.csv')
    for row in rows(src/'usage.csv'):
        keys=('app','arm','unit')
        w=[x for x in srcrows if all(x[k]==row[k] for k in keys)]
        assert len(w)==24 and all(x['complete']=='1' for x in w)
        totals=[]
        for rep in range(3):
            block=[x for x in w if int(x['repeat'])==rep]
            assert len(block)==8
            totals.append(Counter({k:sum(int(x[k]) for x in block) for k in list(block[0])[6:]}))
        pooled={k:sum(t[k] for t in totals) for k in totals[0]}
        defs={'prefetch_accuracy':('intersection','P'),'prefetch_coverage':('intersection','D'),'effective_utilization':('U','D'),
              'overfetch':('P_minus_U',None),'overfetch_fraction':('P_minus_U','P'),'prefetched_unit_consumption_fraction':('U','P'),
              'served_demand_event_fraction':('served_demand_events','demand_events')}
        def ratio(t,n,d):return t[n] if d is None else (t[n]/t[d] if t[d] else None)
        process={k:stats([ratio(t,n,d) for t in totals]) for k,(n,d) in defs.items()}
        data.append(dict(app=row['app'],mode=modes[row['arm']],unit=row['unit'],phase='evaluation',status='complete',
                         observed_processes=3,observed_full_workflows=len(w),pooled_counts=json.dumps(pooled),
                         pooled_metrics=json.dumps({k:ratio(pooled,n,d) for k,(n,d) in defs.items()}),equal_process_metrics=json.dumps(process)))
    save(ev/'current-prefetch-utilization.csv',data)
    u.plot(ev/'current-prefetch-utilization.csv',out)
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
