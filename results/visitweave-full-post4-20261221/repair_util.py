"""Recollect all four modes of the JDrive RW diagnostic only. No timing replacements."""
from phases_s2 import *
import phases_s2 as p
out=H/'usage-inline-v1'
def run():
    seq=read(H/'remaining-v5.json')
    seq['items']=[j for j in seq['items'] if j['app']=='jdrive_rw' and j['kind']=='util']
    assert len(seq['items'])==16
    seq['sources']+=[ref(Z/f) for f in ['repair_util.py','inline_demands.py']]
    verify(seq['sources'])
    if sys.argv[1]=='cell':
        i=int(sys.argv[2])
        assert check(ref(out/'plan.json'))==seq
        save=p.write
        def with_observer(path,data,*a,**kw):
            if path==Path(sys.argv[3])/'version.json':
                ins=data['observer_installers']
                assert [r['module'] for r in ins[-3:]]==['runtime_check','util_joined','http_install']
                ins[-1]=dict(module='inline_demands')
            return save(path,data,*a,**kw)
        p.write=with_observer
        capture(seq,i,Path(sys.argv[3]))
        return
    lock=(H/'controller.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    out.mkdir(exist_ok=True)
    if not (out/'plan.json').exists():write(out/'plan.json',seq)
    assert read(out/'plan.json')==seq
    for i,item in enumerate(seq['items']):
        key=item['key'];target=out/(key+'.json.gz')
        if target.exists():
            prior=json.loads(gzip.decompress(target.read_bytes()))
            assert prior['complete'] and check(prior['archive'])['passed']
            continue
        d=H/'jobs'/(key+'-inline-'+sys.argv[1]);d.mkdir()
        work=STAGE/d.name;work.mkdir()
        cmd=[sys.executable,'-B',__file__,'cell',str(i),str(work)]
        print(time.ctime(),'begin',i,key,flush=True)
        supervise(d,cmd,work)
        compact_row=read(work/'compact.json')
        assert compact_row['complete'], 'preserve incomplete diagnostic'
        assert all(row['complete'] for row in compact_row['usage'])
        proof=roll.archive(work/'index-final.json',d/'archive',release=True)
        stamp(d,'verified',sha=proof['sha256'])
        with gzip.open(target,'xb',compresslevel=3) as f:
            f.write(json.dumps(dict(**compact_row,passed=True,archive=ref(d/'archive/verified.json'),command=cmd,log=ref(d/'events.jsonl')),allow_nan=False).encode())
        print(time.ctime(),'accepted',i+1,key,flush=True)
if __name__=='__main__':run()
