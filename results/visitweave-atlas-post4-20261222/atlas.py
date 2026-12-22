"""Run just the Atlas slice, preserving the original modes, order and workload contracts."""
from phases_s2 import *
from launch import stage
import hashlib
original=M/'visitweave-full-post4-20261221'
def plan():
    src=Z.parent/original.name
    old=Z.parent/'visitweave-postwrite-20261221'
    check(ref(H/'preflight/preflight.json'))
    assert ref(H/'workloads.csv')['sha256']==ref(original/'workloads.csv')['sha256']
    for name,n in [('e2e17-v4',16),('remaining-v5',42)]:
        s=read(original/(name+'.json'))
        verify(s['sources'])
        assert s['commit']==REV and s.get('runtime',s.get('snapshot'))==ref(RT/'files.json')
        s['items']=[r for r in s['items'] if r['app']=='atlas_lineage']
        assert len(s['items'])==n
        for r in s['items']:check(r['parent'])
        paths={Path(r['path']) for r in s['sources'] if not any(Path(r['path']).is_relative_to(p) for p in (src,old))}
        paths.update([*SOURCES,*Z.glob('*.py'),Z/'edge21/edge.patch',Z/'edge21/probe_edge.py'])
        s.update(sources=[ref(p) for p in sorted(paths)],workloads=ref(H/'workloads.csv'),parent_schedule=ref(original/(name+'.json')))
        write(H/(name+'.json'),s)
        print(name,n,len(paths))
def main(tag):
    assert tag.isalnum()
    lock=(H/'atlas.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    s=read(H/'e2e17-v4.json')
    assert len(s['items'])==16 and all(r['app']=='atlas_lineage' for r in s['items'])
    d=read(H/'remaining-v5.json')
    assert len(d['items'])==42 and all(r['app']=='atlas_lineage' for r in d['items'])
    for x in [s,d]:verify(x['sources']+[x['parent_schedule']])
    im=check(s['items'][0]['parent'])['image']
    assert im['app']=='atlas_lineage' and int(im['restored_bytes'])==6499735231
    r=mount(im['app'],im);st=r.rpc('status',record=False)
    assert st['pg_status']==3 and not st['pidfile_exists']
    write(H/('initial-'+tag+'.json'),st)
    stage('e2e-'+tag,'batch_v3.py','run',tag,16)
    stage('remaining-'+tag,'phases_s2.py','run',H/'remaining-v5.json',tag,42)
    assert len(list((H/'accepted').glob('*.json')))==16
    assert len(list((H/'other-v2').glob('*.json.gz')))==42
    for x in [s,d]:verify(x['sources'])
    st=r.rpc('status',record=False)
    assert st['pg_status']==3 and not st['pidfile_exists']
    write(H/('final-'+tag+'.json'),st)
    print('all 58 stopped',flush=True)
if __name__=='__main__':
    if sys.argv[1]=='plan':plan()
    elif sys.argv[1]=='run':main(sys.argv[2])
