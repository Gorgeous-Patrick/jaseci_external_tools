"""Analysis of workflow totals and per-operation results from the completed run."""
from pathlib import Path
import csv, json, sys, statistics as st

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'visitweave-menu-sanity-20261218'))
import report as rep
D=here.parents[1]/'project-notes/measurements'/here.name
metrics=rep.fields+['fg_ready','bg_ready','fg_path','fg_payload','output_rows']
modes=['off','adaptive','adaptive-one']

def extract():
    events=[json.loads(line) for line in (D/'events.jsonl').read_text().splitlines()]
    run=[x for x in events if 'launch' in x and x['launch'][-1]=='measure']
    assert len(run)==1
    events=[e for e in events if e['pid']==run[0]['pid']]
    assert events[-1]['finished'] and not any('error' in e for e in events)
    stopped=events[-2]['stopped']
    assert stopped['pg_status']==3 and not stopped['pidfile_exists']
    plan=rep.fetch(next(x['plan'] for x in events if 'plan' in x))
    for ref in plan['files']:
        assert rep.hashlib.sha256(Path(ref['path']).read_bytes()).hexdigest()==ref['sha256']
    accepted=[e for e in events if 'accepted'in e]
    assert len(accepted)==len(plan['schedule'])==45
    rows=[]
    for case,e in zip(plan['schedule'],accepted):
        s=rep.fetch(e['summary'])
        shape=case['shape']
        assert (s['mode'],s['cell']['repeat'],s['cell']['app'])==(case['mode'],case['rep'],shape)
        assert s['source']['operations']==plan['operations']
        outs=rep.read(D/'capture'/shape/'formal-fixture-app/expected.json')
        rep.business[shape]=rep.business['contao_navigation']
        roles={(x['request_id'],x['role']):x['counts'] for x in s['request_role_counts']}
        for r in rep.records(e):
            assert r['region_templates']==r['block_templates']==1 and r['worker_errors']==0
            k=r['request']
            fg=roles[k,'foreground']
            bg=roles.get((k,'background_prefetch'),{})
            r.update(fg_ready=fg['Ready'],bg_ready=bg.get('Ready',0),
                     fg_path=fg.get('purpose:ordinary_path',0),fg_payload=fg.get('purpose:payload',0),
                     output_rows=len(outs[r['operation']]['rows']))
            assert r['ready']==r['fg_ready']+r['bg_ready']
            assert r['sql']==fg['SENT']+bg.get('SENT',0)
            rows.append(r)
    assert len(rows)==1350 and len({r['pid']for r in rows})==45
    return rows

def summarize(rows,op=False):
    keys=['app','mode']+(['operation'] if op else [])
    procs=[]
    for k,group in rep.grouped(rows,keys+['repeat','pid']):
        assert len(group)==(3 if op else 15)
        procs.append(dict(**k,**{f:sum(r[f] for r in group)/3 for f in metrics}))
    points=[]
    for k,group in rep.grouped(procs,keys):
        assert [r['repeat']for r in group]==[0,1,2]
        points.append(dict(**k,**{f:st.mean(r[f]for r in group)for f in metrics},
            **{'ms_r'+str(r['repeat']):r['http_ms']for r in group}))
    comparisons=[]
    for k,g in rep.grouped(points,[f for f in keys if f!='mode']):
        off,a,c=({r['mode']:r for r in g}[m]for m in modes)
        pct=lambda x,y:100*(1-x/y)
        comparisons.append(dict(**k,off=off['http_ms'],adaptive=a['http_ms'],one=c['http_ms'],
            reduction_pct=pct(a['http_ms'],c['http_ms']),off_reduction_pct=pct(a['http_ms'],off['http_ms']),
            adaptive_ready=a['ready'],one_ready=c['ready'],adaptive_payload=a['payloads'],one_payload=c['payloads'],
            output_rows=a['output_rows'],adaptive_wait=a['wait_ms'],one_wait=c['wait_ms'],
            extra_fg_path=a['fg_path']-c['fg_path'],extra_fg_payload=a['fg_payload']-c['fg_payload'],
            **{'paired_pct_'+str(i):pct(a['ms_r'+str(i)],c['ms_r'+str(i)]) for i in range(3)}))
    return procs,points,comparisons

def main():
    rows=extract()
    ev=[r for r in rows if r['phase']=='evaluation']
    assert len(ev)==675
    dest=D/sys.argv[1]; dest.mkdir()
    rep.dump(dest/'requests.csv',rows)
    for op in (False,True):
        procs,points,comparisons=summarize(ev,op)
        for name,table in [('processes',procs),('means',points),('comparison',comparisons)]:
            rep.dump(dest/(('operation-' if op else '')+name+'.csv'),table)
        if not op:
            for r in comparisons:print(r['app'],*[round(r[k],2) for k in list(r)[1:]])
    print('HTTP',len(rows),'evaluation',len(ev),'errors',sum(x['worker_errors']for x in rows),
          'jobs/regions/waits/fallback',*(sum(r[k]for r in rows)for k in ('jobs','regions','wait_ready','fallback')))

if __name__=='__main__':main()
