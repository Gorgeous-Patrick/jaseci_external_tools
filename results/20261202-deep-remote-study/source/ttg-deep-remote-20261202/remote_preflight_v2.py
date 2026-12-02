"""Read-only clarity1 preflight; no remote directories/services/PG state changed."""
import datetime,hashlib,json,subprocess,time
from pathlib import Path
ROOT=Path('/home/baichuan/jaseci');E=ROOT/'project-notes/measurements/ttg-deep-remote-20261202'
REMOTE=r'''
import os,json,pathlib,platform,shutil,subprocess,socket
from datetime import datetime,timezone
H=pathlib.Path.home()
def command(argv):
 try:
  r=subprocess.run(argv,capture_output=True,text=True,timeout=10)
  return dict(argv=argv,returncode=r.returncode,stdout=r.stdout.strip(),stderr=r.stderr.strip())
 except Exception as e:return dict(argv=argv,error=type(e).__name__+': '+str(e))
mem={}
for line in pathlib.Path('/proc/meminfo').read_text().splitlines():
 k,v=line.split(':',1)
 if k in('MemTotal','MemAvailable','SwapTotal','SwapFree'):mem[k]=v.strip()
storage=[]
for p in [H,pathlib.Path('/tmp'),pathlib.Path('/dev/shm'),pathlib.Path('/scratch'),pathlib.Path('/scratch')/H.name,pathlib.Path('/local'),pathlib.Path('/data')]:
 if p.is_dir():
  d=shutil.disk_usage(p);v=os.statvfs(p);storage.append(dict(path=str(p),total_bytes=d.total,free_bytes=d.free,writable=os.access(p,os.W_OK),free_inodes=v.f_favail,mount=command(['findmnt','-n','-o','SOURCE,FSTYPE,OPTIONS','-T',str(p)])))
candidates=set()
for prog in('pg_config','postgres','pg_ctl','initdb','psql'):
 p=shutil.which(prog)
 if p:candidates.add(str(pathlib.Path(p).resolve().parent))
for pat in('/usr/lib/postgresql/*/bin','/usr/pgsql-*/bin',str(H/'.cache/jac/pg/dist/*/bin')):
 import glob
 for p in glob.glob(pat):candidates.add(p)
for p in('/usr/local/pgsql/bin',str(H/'.local/pgsql/bin')):
 if pathlib.Path(p).is_dir():candidates.add(p)
pg=[]
for b in sorted(candidates):
 programs={n:str(pathlib.Path(b)/n)for n in('postgres','pg_ctl','initdb','psql','pg_config')if(pathlib.Path(b)/n).is_file()}
 pg.append(dict(bindir=b,programs=programs,versions={n:command([p,'--version'])for n,p in programs.items()}))
ps=command(['ps','-C','postgres,postmaster,pg_ctl','-o','user=,pid=,ppid=,args='])
ports=command(['ss','-H','-ltn'])
print(json.dumps(dict(passed=True,mode='READ_ONLY',observed_utc=datetime.now(timezone.utc).isoformat(),host=platform.node(),os=platform.platform(),machine=platform.machine(),uid=os.getuid(),user=H.name,home=str(H),cpu_count=os.cpu_count(),cpu_affinity=len(os.sched_getaffinity(0)),loadavg=pathlib.Path('/proc/loadavg').read_text().strip(),memory=mem,storage=storage,postgres=pg,postgres_processes=ps,listeners=ports,ssh_route=os.environ.get('SSH_CONNECTION'),python=platform.python_version(),scope='No remote writes/servicechanges/DBconnections; existing PG processes/listeners inventoried only.')))
'''
def main():
 stamp='preflight-v2';start=time.time_ns();argv=['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=15','-o','StrictHostKeyChecking=accept-new','-o','UserKnownHostsFile='+str(E/'known_hosts'),'baichuan@clarity1.eecs.umich.edu','python3 -']
 r=subprocess.run(argv,input=REMOTE,capture_output=True,text=True,timeout=90)
 (E/(stamp+'.stdout')).write_text(r.stdout);(E/(stamp+'.stderr')).write_text(r.stderr)
 value=dict(passed=r.returncode==0,returncode=r.returncode,started_ns=start,ended_ns=time.time_ns(),observed_local_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),ssh_endpoint='baichuan@clarity1.eecs.umich.edu',hostkey_policy='Userauthorizedfirst-useTOFU accept-new in study-ownedknown_hosts;failchangedexistingkey;NOTindependentlyauthenticated',source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
 if (E/'known_hosts').exists():
  key=subprocess.run(['ssh-keygen','-lf',str(E/'known_hosts')],capture_output=True,text=True);value['first_seen_hostkey_fingerprint']=key.stdout.strip()
 if r.returncode==0:
  value['remote']=json.loads(r.stdout);assert value['remote']['passed']
 else:value['failure']=r.stderr.strip()
 p=E/(stamp+'.json');p.write_text(json.dumps(value,indent=2)+'\n');print(json.dumps(dict(passed=value['passed'],result=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),returncode=r.returncode,failure=value.get('failure'))),flush=True)
 raise SystemExit(r.returncode)
if __name__=='__main__':main()
