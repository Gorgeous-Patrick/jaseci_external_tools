"""Use the exact two logged statements on the owned restored read-only DB only."""
import os,sys,hashlib,json,tarfile,re,subprocess,time,uuid
from pathlib import Path
os.umask(0o077)
D=Path(__file__).resolve().parent
M=D.parents[1]/'project-notes/measurements'
sys.path.insert(0,str(D.parent/'visitweave-db-volume-images-20261216'))
from image import RestoredRemote
from remote_owned import Remote
def sha(data):return hashlib.sha256(data).hexdigest()
def read(file):return json.loads(Path(file).read_bytes())
def checked(r):
    x=Path(r['path']).read_bytes()
    assert sha(x)==r['sha256']
    return json.loads(x)
from inline_rows import project
def load_sql(arm,inline=False):
    path=M/'visitweave-openmrs-overhead-20261226/private-logs'/(arm+'-shape.tar.gz')
    with tarfile.open(path) as t:
        for r in map(json.loads,t.extractfile(t.getnames()[-1])):
            if r.get('sql','').startswith('SELECT n1.id, e1.id, n1.kind') or r.get('event',{}).get('phase')=='ready':
                if 'event'in r:r=r['event']['statements'][5]
                sql=r['sql']
                assert sha(sql.encode())=={'off':'041579a0c2cdc8bd45049ecad17fb2379da989eb49d82a68e73eac079a48a097','base-wait':'63fc9c488985c81d319f8152cd20cfbeceab48240924980b7461c82352f41d2a'}[arm]
                if inline:
                    inner=sql.split(' as vw_order FROM (',1)[1].split(') r),\n picked AS',1)[0]
                    sql=project(inner)
                    assert sql and sql.count('n.version')==2
                names=[]
                def subst(m):
                    k=m.group(1)
                    if k not in names:names.append(k)
                    return '$'+str(names.index(k)+1)
                txt=re.sub(r'(?<!:):([a-zA-Z0-9_]+)',subst,sql)
                if not inline and 'pos_sql' in r:assert txt==r['pos_sql']
                return dict(text=txt,names=names,sha=sha(sql.encode()))
def setup():
    d=read(M/'visitweave-full-20261226/e2e17-v4.json')
    row=next(r for r in d['items']if r['app']=='openmrs_concept_set' and r['stage']=='main')
    im=checked(row['parent'])['image']
    assert im['database']=='vwvol_openmrs_concept_set_v1_build'
    s=read(Path(im['seed'])/'private/seed-binding.json')
    data=dict(actor=str(uuid.UUID(s['selected_actor'])),off=load_sql('off'),base=load_sql('base-wait'),fast=load_sql('base-wait',True),
              examples=[dict(origin=str(uuid.UUID(s['selected_mapping'][k])),n=n)for k,n in [('set:0',4),('set:127',2),('set:254',5),('set:empty',0)]])
    return im,data
def paused():
    s=Path('/proc/2425313/stat').read_text().split()
    assert s[2]=='T' and s[21]=='687016482'
def run(tag,im,data):
    assert __debug__ and tag.isalnum()
    out=M/D.name/tag
    out.mkdir(mode=0o700)
    r=RestoredRemote(im['owner'])
    def stamp(name,**args):
        with (out/'lifecycle.jsonl').open('a') as f:print(json.dumps(dict(event=name,pid=os.getpid(),t=time.time(),**args)),file=f)
    def stopped():
        v=r.rpc('status',record=False)
        stamp('status',pg_status=v['pg_status'],pidfile=v['pidfile_exists'])
        assert v['pg_status']==3 and not v['pidfile_exists']
    conn=r.connection_url(r.reservation['port'],im['database'])
    paused();stopped()
    stamp('launch',db=im['database'],sql=[data[k]['sha'] for k in ['off','base','fast']])
    r.rpc('start',record=False)
    try:
        paused()
        p=subprocess.run(['node',str(D/'plan_probe.js')],input=json.dumps(data),capture_output=True,text=True,
                timeout=45,env=dict(os.environ,DATABASE_URL=conn))
        stamp('exit',code=p.returncode)
        if p.returncode:raise RuntimeError(p.stderr[:400])
        rows=json.loads(p.stdout)
        (out/'plans.json').write_text(json.dumps(rows,indent=2))
        for v in rows['groups']:print(v['n'],v['arm'],v['metrics'])
    finally:
        r.rpc('stop',record=False);stopped()
if __name__=='__main__':
    im,data=setup()
    if sys.argv[1]!='check':run(sys.argv[1],im,data)
    else:print(data['off']['names'],data['base']['names'])
