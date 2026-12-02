"""Local SSH controller; no Jac/runtime code is deployed to clarity1."""
import argparse,datetime,hashlib,json,os,shlex,subprocess,uuid
from pathlib import Path
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1];E=ROOT/'project-notes/measurements/ttg-deep-remote-20261202';HOST='baichuan@clarity1.eecs.umich.edu'
def ref(p):return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def ssh_args():return ['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=15','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile='+str(E/'known_hosts'),HOST]
def rpc(action,owner):
 command=shlex.join(['python3','-',action,owner]);r=subprocess.run(ssh_args()+[command],input=(OWN/'remote_agent.py').read_text(),capture_output=True,text=True,timeout=110)
 if r.returncode:raise RuntimeError('Remoteowned'+action+'failed:'+r.stderr.strip())
 return json.loads(r.stdout)
def main(action):
 path=E/'remote-reservation-v1.json'
 if action=='init':
  assert not path.exists();v=dict(owner=str(uuid.uuid4()),host=HOST,remote_root='/home/baichuan/.local/share/ttg-deep-remote-20261202',port=55432,agent=ref(OWN/'remote_agent.py'),created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat());path.write_text(json.dumps(v,indent=2)+'\n')
 else:v=json.loads(path.read_text());assert v['agent']==ref(OWN/'remote_agent.py')
 result=rpc(action,v['owner'])
 if action=='init':
  secret=rpc('credentials',v['owner']);fd=os.open(E/'pg-secret.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,'w')as f:json.dump(secret,f)
  result['credentials']='Study-private file0600;secret NOTprinted orsource-manifested'
 p=E/(f'remote-{action}-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S')+'.json');p.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(passed=True,result=ref(p),details=result)),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('action',choices=('init','status','start','stop'));a=p.parse_args();main(a.action)
