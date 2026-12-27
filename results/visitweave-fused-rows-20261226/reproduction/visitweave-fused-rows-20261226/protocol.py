"""Separate measurement process, same cell descriptor. No timers on primary E2E."""
from sanity import *
import gzip
def main(tag,app,mode,arm,child=False):
    assert __debug__ and tag.isalnum() and arm in ('fast','stock')
    paused()
    seq=setup()
    seq['sources']+=[ref(x) for x in [D/'client_costs.py',Path(__file__)]]
    p.verify(seq['sources'])
    i,=[i for i,r in enumerate(seq['items']) if r['app']==app and r['stage']=='main' and r['cell']['mode']==mode and r['cell']['repeat']==0]
    r=seq['items'][i]
    name=app+'-'+mode+'-'+arm
    d=H/tag/name;work=T/(tag+'-'+name)
    if not child:
        lock=(H/'controller.lock').open('a')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        d.mkdir(parents=True);work.mkdir()
        print(name,'start',time.ctime(),flush=True)
        b.supervise(d,[sys.executable,'-B',str(D/'protocol.py'),tag,app,mode,arm,'child'],work)
        idx=read(work/'index-final.json')
        assert idx['passed'] and idx['source_after_passed'] and idx['stopped']['pg_status']==3 and not idx['stopped']['pidfile_exists']
        v=read(work/('metrics.json' if i<272 else 'compact.json'))
        h.shortcut_proof(work,r)
        fast=[read(x) for x in work.rglob('fast-proof.json')]
        assert len(fast)==int(arm=='fast')
        write(d/'index.json',dict(index=idx,source=seq['sources'],workflows=v['workflows'],fast=fast))
        src,=work.rglob('cpu.jsonl')
        with gzip.open(d/'cpu.jsonl.gz','xb') as out:out.write(src.read_bytes())
        assert gzip.open(d/'cpu.jsonl.gz').read()==src.read_bytes()
        print(name,'ok',fast,time.ctime(),flush=True)
    else:
        orig=h.adapt
        def adapt(v,m):
            w=orig(v,m)
            w['python_paths'].append(str(D))
            if arm=='fast':w['observer_installers'].append(dict(module='inline_rows'))
            w['observer_installers'].append(dict(module='client_costs'))
            return w
        h.adapt=adapt
        h.prepare(r,work)
        b.H=H
        if i<272:b.cell(seq,i,work)
        else:p.capture(seq,i,work)
        p.verify(seq['sources'])
        paused()
if __name__=='__main__':main(*sys.argv[1:])
