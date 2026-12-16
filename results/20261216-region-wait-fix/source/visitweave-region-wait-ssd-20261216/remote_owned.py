"""Dedicated comparison cluster; never uses/restarts any previous study PG."""
import json, os, shlex, subprocess, uuid, datetime
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HOST = 'baichuan@clarity1.eecs.umich.edu'
# Same endpoint, resolved before this study binding. Host key identity remains
# the DNS name; the pinned address avoids transient resolver failures mid-run.
SSH_ADDRESS = '141.212.48.139'
KNOWN = ROOT/'project-notes/measurements/ttg-deep-remote-20261202/known_hosts'

def ssh():
    return ['ssh','-T','-o','HostName='+SSH_ADDRESS,'-o','HostKeyAlias=clarity1.eecs.umich.edu',
            '-o','BatchMode=yes','-o','ConnectTimeout=15','-o','StrictHostKeyChecking=yes',
            '-o','UserKnownHostsFile='+str(KNOWN),HOST]

class Remote:
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.reservation = json.loads((self.directory/'reservation.json').read_text())
        assert self.reservation['study']=='visitweave-region-wait-ssd-v2-20261216'
    @classmethod
    def initialize(cls, directory):
        directory=Path(directory).resolve();directory.mkdir(mode=0o700)
        check=subprocess.run(ssh()+['python3 -'],input='''import socket,shutil,json
ports=[]
for p in (55436,):
 with socket.socket() as s:
  try:s.bind(('127.0.0.1',p));ports.append(p)
  except OSError:pass
print(json.dumps({'ports':ports,'free_bytes':shutil.disk_usage('/data/fast/baichuan/visitweave/active').free}))
''',text=True,capture_output=True,timeout=30)
        assert check.returncode==0,check.stderr
        capacity=json.loads(check.stdout);assert capacity['ports'] and capacity['free_bytes']>50*1024**3 + 24*10**9 + 20*1024**3
        owner=str(uuid.uuid4())
        record=dict(study='visitweave-region-wait-ssd-v2-20261216',owner=owner,port=capacity['ports'][0],
                    remote_root='/data/fast/baichuan/visitweave/active/visitweave-region-wait-ssd-v2-20261216-'+owner[:8],
                    capacity=capacity,host=HOST)
        (directory/'reservation.json').write_text(json.dumps(record,indent=2))
        remote=cls(directory);remote.rpc('init')
        private=remote.rpc('credentials',record=False)
        fd=os.open(directory/'credentials.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:json.dump(private,f)
        return remote
    @classmethod
    def initialize_case(cls, directory, *, shared_directory, database):
        """Reuse only this suite's NEW stopped owner; each app gets a new DB."""
        directory=Path(directory).resolve();shared_directory=Path(shared_directory).resolve()
        assert directory != shared_directory and not directory.exists()
        assert database.startswith('vwref_') and database.replace('_','').isalnum()
        if not shared_directory.exists():
            shared_directory.parent.mkdir(parents=True,exist_ok=True)
            cls.initialize(shared_directory)
        shared=cls(shared_directory)
        state=shared.rpc('status',record=False)
        assert state['pg_status']==3 and not state['pidfile_exists']
        claims=shared_directory/'case-databases.jsonl'
        rows=[json.loads(x) for x in claims.read_text().splitlines()] if claims.exists() else []
        assert all(x['database']!=database and x['directory']!=str(directory) for x in rows)
        directory.mkdir(mode=0o700)
        (directory/'reservation.json').write_text(json.dumps(shared.reservation,indent=2))
        source=shared_directory/'credentials.json'
        assert not source.is_symlink() and source.stat().st_mode & 0o077 == 0
        fd=os.open(directory/'credentials.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as stream:stream.write(source.read_bytes())
        with claims.open('a') as stream:
            stream.write(json.dumps(dict(database=database,directory=str(directory),owner=shared.reservation['owner']))+'\n')
            stream.flush();os.fsync(stream.fileno())
        return cls(directory)
    def rpc(self, action, record=True, expected_sha256=None):
        r=self.reservation
        args=['python3','-',action,r['owner'],r['remote_root'],str(r['port'])]
        if expected_sha256 is not None:
            assert action == 'ack_duration' and len(expected_sha256) == 64
            args.append(expected_sha256)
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
        return 'postgresql://'+quote(secret['user'],safe='')+':'+quote(secret['password'],safe='')+'@'+SSH_ADDRESS+':'+str(self.reservation['port'])+'/'+quote(database,safe='')
    def tunnel_argv(self, local_port):
        raise AssertionError('Direct diagnostic must not launch a DB SSH tunnel')
