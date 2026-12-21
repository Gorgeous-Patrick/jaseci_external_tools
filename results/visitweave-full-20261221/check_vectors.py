from deep_exchanges import ssh,shlex,tarfile,subprocess,io
from results import *
import os
sys.path.insert(0,str(Z.parent/'ttg-complete-counts-20261209'))
import analyze
P=H/'count-review'
def get_raw(r):
    refx=r['graph']['source']['trace'];out=P/(r['item']['key']+'.json.gz')
    if not out.exists():
        arc=check(r['archive']);mapping=check(arc['restore_map'])
        assert arc['passed'] and arc['map_sha256']==arc['restore_map']['sha256']
        assert arc['path'].startswith('/home/baichuan/data/visitweave/cold-storage/db-images/')
        assert Path(arc['path']).name.startswith('batch-') and '..' not in Path(arc['path']).parts
        data=subprocess.run(ssh()+[shlex.join(['cat','--',arc['path']])],timeout=300,capture_output=True,check=True).stdout
        assert len(data)==arc['bytes'] and hashlib.sha256(data).hexdigest()==arc['sha256']
        f,=[i for i in mapping['files'] if i['sha256']==refx]
        with tarfile.open(fileobj=io.BytesIO(data),mode='r|gz') as a:
            for t in a:
                if t.name==f['relative']:
                    raw=a.extractfile(t).read();break
        assert hashlib.sha256(raw).hexdigest()==refx
        with gzip.open(out,'xb',compresslevel=1)as w:w.write(raw)
    raw=gzip.decompress(out.read_bytes())
    assert hashlib.sha256(raw).hexdigest()==refx
    return json.loads(raw)
def vector(r):
    data=get_raw(r);acc=[x for x in data['events']if x['kind']=='native_access']
    ops=list(dict.fromkeys(x['operation_id']for x in acc))
    v=analyze._access_vector(acc,ops)
    assert analyze._vector_sha(v)==r['graph']['vector'],(ops,r['item']['key'])
    return [x for op in v for x in op['accesses']]
def pairs():
    for app in ids:
        a,b=[load(next((H/'other-v2').glob(f'counts-{app}-main-*-{m}.json.gz')))['graph']for m in ['off','base']]
        if a['vector']==b['vector']:continue
        yield app,[load(next((H/'other-v2').glob(f'counts-{app}-main-*-{m}.json.gz')))for m in ['off','base']]
if __name__=='__main__':
    os.umask(0o077);P.mkdir(exist_ok=True)
    for app,rows in pairs():
        for r in rows:get_raw(r)
    for app,rows in pairs():
        a,b=map(vector,rows)
        diff=[(x,y)for x,y in zip(a,b,strict=True)if x!=y]
        print(app,len(diff),Counter(k for x,y in diff for k in x if x[k]!=y[k]))
        for x,y in diff[:1]:
            for k in x:
                if x[k]!=y[k]:print(k,str(x[k])[:330],str(y[k])[:330])

def verified_pairs():
    # Reproduce both original digests, then compare the per-access identities.
    result={}
    for app,rr in pairs():
        a,b=map(vector,rr)
        n=0
        for i,j in zip(a,b,strict=True):
            if i==j:continue
            assert len(i['cache_keys'])==1 and i['cache_keys'][0]['key_status']=='exact'
            assert dict(i,cache_keys=i['cache_keys']*2)==j
            n+=1
        assert n>0
        result[app]=dict(total=len(a),duplicated_key_probes=n,
          vectors=[x['graph']['vector']for x in rr],traces=[x['graph']['source']['trace'] for x in rr],
          note='One Base lookup identity repeated inside a single observed Access; no Access removed.',
          archives=[x['archive']for x in rr])
    return result
