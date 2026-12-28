"""Second, clean restoration of the JDrive image. The original restored copy was used for RW."""
import json, subprocess, time, shlex, sys, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
DIR=ROOT/'reproduction/visitweave-db-volume-images-20261216'
Y=ROOT/'project-notes/measurements'/Path(__file__).parent.name
sys.path.insert(0,str(DIR))
from image import RestoredRemote,Remote,ssh
NAME='restore-data-full-dec28a-20261228'
class CleanRemote(RestoredRemote):
    def rpc(self,action,record=True,expected_sha256=None):
        assert action in ('status','start','stop','health')
        r=self.reservation
        if action=='start':
            for c in (Remote,RestoredRemote):
                status=c(self.directory).rpc('status',record=False)
                assert status['pg_status']==3 and not status['pidfile_exists']
        agent=(DIR/'restore_agent.py').read_text().replace("'restore-data-v1'",repr(NAME)).replace("'startup.log'","'startup-full-dec28a-20261228.log'")
        result=subprocess.run(ssh()+[shlex.join(['python3','-',action,r['owner'],r['remote_root'],str(r['port'])])],input=agent,text=True,capture_output=True,timeout=180,check=True)
        v=json.loads(result.stdout)
        with (Y/'lifecycle-clean.jsonl').open('a') as f:
            f.write(json.dumps(dict(action=action,time=time.time(),data=NAME,result=v))+'\n')
        return v

if __name__=='__main__':
    app=sys.argv[1]
    assert app in ('jdrive','openfga_check')
    src,=(Y.parent/'visitweave-large-db-study-20261216').glob(app+'-main-*/plan.json')
    img=json.loads(src.read_text())['image']
    r=json.loads(Path(img['image']).read_text())
    assert r['passed'] and r['full_file_readback']
    code=(DIR/'cold_image_fast.py').read_text()
    assert hashlib.sha256(code.encode()).hexdigest()==r['binding']['cold_source_sha256']
    for c in (Remote,RestoredRemote):
        state=c(img['owner']).rpc('status',record=False)
        assert state['pg_status']==3 and not state['pidfile_exists'] and state['free_bytes']>70*1024**3
    remote="""
import json, sys, subprocess, hashlib, os, types, shutil
from pathlib import Path
r,code,name=json.load(sys.stdin)
root=Path(r['binding']['root'])
owner=json.loads((root/'owner.json').read_text())
assert not root.is_symlink() and owner['uid']==os.getuid() and owner['owner']==r['binding']['owner']
assert shutil.disk_usage(root).free>70*1024**3
manifest=Path(r['manifest'])
assert hashlib.sha256(manifest.read_bytes()).hexdigest()==r['manifest_sha256']
assert hashlib.sha256(code.encode()).hexdigest()==r['binding']['cold_source_sha256']
m=types.ModuleType('cold');exec(compile(code,'cold_image_fast.py','exec'),m.__dict__)
def stopped():
    assert not list(root.glob('*/postmaster.pid'))
    for d in [root/'data',root/'restore-data-v1']:
        assert subprocess.run([owner['bindir']+'/pg_ctl','-D',str(d),'status'],capture_output=True).returncode==3
        assert not (d/'postmaster.pid').exists()
    return dict(pg_status=3,pidfile_exists=False)
print('verifying and restoring',name,flush=True)
out=m.restore(r['archive']['path'],str(manifest),root/name,owner_binding=r['binding'],pg_status_fn=stopped)
assert out['restored'] and out['files']==r['files']
print(json.dumps(dict(archive=r['archive'],files=out['files'],passed=True,destination=str(root/name))))
"""
    subprocess.run(ssh()+[shlex.join(['python3','-u','-c',remote])],input=json.dumps([r,code,NAME]),text=True,timeout=1200,check=True)
