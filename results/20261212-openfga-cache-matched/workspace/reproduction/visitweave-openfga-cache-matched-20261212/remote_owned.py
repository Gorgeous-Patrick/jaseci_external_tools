"""Dedicated comparison cluster; never uses/restarts any previous study PG."""
import json, os, shlex, subprocess, uuid, datetime
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HOST = 'baichuan@clarity1.eecs.umich.edu'
KNOWN = ROOT/'project-notes/measurements/ttg-deep-remote-20261202/known_hosts'

def ssh():
    return ['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=15','-o','StrictHostKeyChecking=yes',
            '-o','UserKnownHostsFile='+str(KNOWN),HOST]

class Remote:
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.reservation = json.loads((self.directory/'reservation.json').read_text())
        assert self.reservation['study']=='visitweave-openfga-cache-matched-20261212'
    @classmethod
    def initialize(cls, directory):
        directory=Path(directory).resolve();directory.mkdir(mode=0o700)
        check=subprocess.run(ssh()+['python3 -'],input='''import socket,shutil,json
ports=[]
for p in (55436,55437,55438):
 with socket.socket() as s:
  try:s.bind(('127.0.0.1',p));ports.append(p)
  except OSError:pass
print(json.dumps({'ports':ports,'free_bytes':shutil.disk_usage('/home/baichuan').free}))
''',text=True,capture_output=True,timeout=30)
        assert check.returncode==0,check.stderr
        capacity=json.loads(check.stdout);assert capacity['ports'] and capacity['free_bytes']>12*1024**3
        owner=str(uuid.uuid4())
        record=dict(study='visitweave-openfga-cache-matched-20261212',owner=owner,port=capacity['ports'][0],
                    remote_root='/home/baichuan/.local/share/visitweave-openfga-cache-matched-20261212-'+owner[:8],
                    capacity=capacity,host=HOST)
        (directory/'reservation.json').write_text(json.dumps(record,indent=2))
        remote=cls(directory);remote.rpc('init')
        private=remote.rpc('credentials',record=False)
        fd=os.open(directory/'credentials.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:json.dump(private,f)
        return remote
    def rpc(self, action, record=True):
        r=self.reservation
        args=['python3','-',action,r['owner'],r['remote_root'],str(r['port'])]
        result=subprocess.run(ssh()+[shlex.join(args)],input=(HERE/'remote_agent.py').read_text(),
                              text=True,capture_output=True,timeout=180)
        if result.returncode:
            (self.directory/'remote-error.log').open('a').write(result.stderr)
            raise RuntimeError('Owned remote action failed: '+action)
        value=json.loads(result.stdout)
        if record:
            with (self.directory/'lifecycle.jsonl').open('a') as f:
                f.write(json.dumps(dict(action=action,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),result=value))+'\n')
        return value
    def connection_url(self, local_port, database):
        secret=json.loads((self.directory/'credentials.json').read_text())
        return 'postgresql://'+quote(secret['user'],safe='')+':'+quote(secret['password'],safe='')+'@127.0.0.1:'+str(local_port)+'/'+quote(database,safe='')
    def tunnel_argv(self, local_port):
        return ssh()[:-1]+['-N','-o','ExitOnForwardFailure=yes','-o','ServerAliveInterval=15','-L',
                         f"127.0.0.1:{local_port}:127.0.0.1:{self.reservation['port']}",HOST]
