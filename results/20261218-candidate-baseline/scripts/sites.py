"""Cross-check successful and empty worker batches by actual compiled block."""
from study import D, read, j
from fold import savecsv
from attribution import kind
import sys, json, gzip
from pathlib import Path
from collections import Counter

def main(out):
    sites, wire = Counter(), Counter()
    for entry in read(out/'fold.json')['records']:
        if 'analysis' not in entry:continue
        p = Path(entry['summary']['path']).parent
        s = read(entry['summary']['path'])
        app, mode = s['cell']['app'], s['mode']
        catalog = read(D/app/'catalog.json')
        line = {b['block_id']:','.join(str(m['line']) for m in b['descriptor']['members'])
                for w in catalog['walkers'] for b in w['blocks']}
        ops = {r['request_id']:r['operation_id'] for w in s['workflows'][3:] for r in w['business_requests']}
        a = read(p/'analysis/summary.json')
        f = p/'analysis/exchanges.jsonl.gz'
        assert j.ref(f)['sha256']==a['outputs']['exchanges']['sha256']
        observed = Counter()
        for r in map(json.loads,gzip.open(f,'rt')):
            if r['request_id'] not in ops:continue
            assert r['phase']=='evaluation'
            op = ops[r['request_id']]
            observed[r['role']]+=1
            for label in (op,'ALL'):
                wire[app,mode,label,r['role'],r['fig7_category'] or 'unclassified']+=1
        active = {}
        seen = Counter()
        f = p/('server-2-process-%d.events.jsonl'%s['business_pid'])
        for r in map(json.loads,f.open()):
            rid = r.get('origin_request_id')
            if rid not in ops:continue
            if r['kind']=='db_protocol_exchange':
                seen[r['role']]+=1
                if r['role']=='background_prefetch':
                    state=active[rid]
                    state['batches']+=1
                    state['sql'].extend(map(kind,r['sqls']))
            if r['kind']!='background_sql_job':continue
            n = r['native_event']
            if n['phase']=='started':
                assert rid not in active
                active[rid]=dict(id=r['job_id'],line=line[n['sql_block_id']] if n.get('sql_block_id') else 'no_block',
                    slot=n['region'][-1],batches=0,sql=[],outcome='no_completion',paths=None,payloads=None)
            elif n['phase'] in ('completed','failed','cancelled'):
                active[rid].update(outcome=n['phase'], paths=n.get('paths'),payloads=n.get('payloads'))
            elif n['phase']=='finished':
                st=active.pop(rid)
                assert st['id']==r['job_id']
                typ = ('no_sql' if not st['batches'] else
                       'control_only' if set(st['sql'])=={'control'} else 'data')
                if typ=='control_only' and st['outcome']=='completed':
                    assert st['paths']==st['payloads']==0
                for label in (ops[rid],'ALL'):
                    sites[app,mode,label,st['line'],st['slot'],typ,st['outcome'],st['batches']]+=1
        assert not active and observed==seen
    for name,values,fields in (('site-jobs',sites,'source_line checkpoint job_sql outcome exchanges_per_job'),
                                 ('wire-classes',wire,'role category')):
        cols=('app mode op '+fields).split()
        savecsv(out/(name+'.csv'),[dict(zip(cols,k),observations=v,per_workflow=v/24) for k,v in sorted(values.items())])

if __name__=='__main__':main(D/sys.argv[1])
