"""Reconcile receipts and source-bound archive maps for every new unit."""
from results_checked import *
import datetime as dt
from batch_v3 import REV
def stamp(t):
    return dt.datetime.fromtimestamp(t,dt.timezone.utc).isoformat()
def reconcile():
    schedules=[read(H/f) for f in ('e2e17-v4.json','remaining-v5.json')]
    assert all(s['commit']==REV for s in schedules)
    assert len(schedules[1]['items'])==753
    for s in schedules:
        for f in s['sources']:assert ref(f['path'])==f,f['path']
    repair=read(H/'usage-inline-v1/plan.json')
    assert len(repair['items'])==16 and all(i in schedules[1]['items'] for i in repair['items'])
    for f in repair['sources']:assert ref(f['path'])==f
    planned={i['key']:{k:v for k,v in i.items() if k!='binding'} for s in schedules for i in s['items']}
    assert len(planned)==1025
    result=[]
    for row in records():
        j=row['item'];k=j['key']
        assert j==planned.pop(k),k
        a=check(row['archive']);m=check(a['restore_map'])
        assert a['verified_members']==len(m['files']) and a['bytes']>0
        refs={f['path']:f['sha256'] for f in m['files']}
        assert len(refs)==len(m['files'])
        for f in (row['summary'],m['index']):assert refs[f['path']]==f['sha256']
        i=check(m['index']);pg=i['stopped']
        assert i['passed'] and i['source_after_passed'] and pg['pg_status']==3 and not pg['pidfile_exists']
        assert len(i['completed'])==1 and pg['owner']==a['owner']
        closed=i['completed'][0]['receipt']
        assert refs[closed['path']]==closed['sha256']
        log=row['log'];assert ref(log['path'])==log
        events=list(map(json.loads,Path(log['path']).read_text().splitlines()))
        start,=[x for x in events if x['event']=='started']
        end,=[x for x in events if x['event']=='exit']
        rechecked='recheck' in row
        assert end['code']==int(rechecked) and not end['error']
        if rechecked:assert check(row['recheck'])['capture_passed']
        samples=[x for x in events if x['event']=='sample']
        result.append(dict(key=k,app=j['app'],stage=j['stage'],kind=j.get('kind','e2e'),
                 start_utc=stamp(start['ts']),end_utc=stamp(end['ts']),pid=start['pid'],wrapper_exit=end['code'],rechecked=rechecked,
                 command=json.dumps(start['command']),log=log['path'],log_sha=log['sha256'],peak_sampled_rss=max(x['rss'] for x in samples),
                 min_free_bytes=min(x['free'] for x in samples),archive=a['path'],archive_sha=a['sha256'],archive_bytes=a['bytes'],
                 restore_map=a['restore_map']['path'],map_sha=a['map_sha256'],verified_members=a['verified_members'],summary_sha=row['summary']['sha256'],
                 pg_status=pg['pg_status'],pidfile_exists=pg['pidfile_exists']))
    assert not planned and len({r['archive'] for r in result})==1025
    assert not any(r['rechecked'] for r in result)
    assert [r['end_utc'] for r in sorted(result,key=lambda x:x['start_utc'])]==sorted(r['end_utc'] for r in result)
    return sorted(result,key=lambda x:x['start_utc'])
if __name__=='__main__':
    rows=reconcile()
    print(Counter((r['kind'],r['stage']) for r in rows))
    print(rows[0]['start_utc'],rows[-1]['end_utc'],min(r['min_free_bytes'] for r in rows),max(r['peak_sampled_rss'] for r in rows))
    if len(sys.argv)>1:csvfile(Path(sys.argv[1]),rows)
