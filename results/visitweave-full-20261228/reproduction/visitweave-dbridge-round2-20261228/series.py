from layout import *
import subprocess,time,sys,os,fcntl,traceback
def index():
    out={}
    for f in (Y/'jobs').glob('*/done.json'):
        d=js(f)
        for r in d.values():assert ref(r['path'])==r
        q=js(d['measurement']['path']);k=(q['app'],q['stage'],q['rep'])
        assert k not in out
        out[k]=q['tag']
    return out
def journal(**kw):
    with (Y/'queue.jsonl').open('a') as f:
        print(json.dumps(dict(wall=time.time(),**kw)),file=f,flush=True);os.fsync(f.fileno())
    print(time.ctime(),kw,flush=True)
if __name__=='__main__':
    os.umask(0o077)
    guard=(Y/'controller.lock').open('a')
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    slug=sys.argv[1]
    names=['daytrader','openmrs_concept_set','erpnext_cost_rollup','assembly_bom','keycloak_attribute_inheritance','contao_navigation','typo3_menu']
    names+= [a for a in sizes if a not in names and not a.endswith('_rw')]+['jdrive_rw','openfga_rw']
    assert set(names)==sizes.keys()
    todo=[(a,i['stage'],i['cell']['repeat']) for a in names for i in sorted(items(),key=lambda i:(i['stage']=='main',i['cell']['repeat'])) if i['app']==a]
    assert len(set(todo))==len(todo)==74
    for n,k in enumerate(todo):
        if k in index():continue
        tag=f'db25b-{slug}-{n:03}'
        cmd=[sys.executable,'-Bu',str(X/'run.py'),':'.join(map(str,(*k,tag)))]
        p=subprocess.Popen(cmd)
        journal(pid=p.pid,cmd=cmd,key=k,tag=tag)
        rc=p.wait()
        journal(exit=rc,tag=tag,accepted=len(index()))
        if rc:sys.exit(rc)
    assert set(index())==set(todo)
    journal(main_finished=True)
