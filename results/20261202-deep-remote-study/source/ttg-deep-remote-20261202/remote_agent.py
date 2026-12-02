"""Study-only PostgreSQL lifecycle. Executed by remote Python, never Jac."""
import datetime,hashlib,json,os,pathlib,socket,subprocess,sys,time
ROOT=pathlib.Path.home()/'.local/share/ttg-deep-remote-20261202';DATA=ROOT/'data';BIN=pathlib.Path.home()/'.cache/jac/pg/dist/linux-amd64-18.6.0/bin';PORT=55432
ACTION,OWNER=sys.argv[1:3]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):
 with p.open('x')as f:json.dump(v,f,indent=2);f.write('\n')
def record(action,**kw):
 with(ROOT/'lifecycle.jsonl').open('a')as f:f.write(json.dumps(dict(action=action,owner=OWNER,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),**kw))+'\n')
def checked():
 v=json.loads((ROOT/'owner.json').read_text());assert v['owner']==OWNER and v['root']==str(ROOT)and v['uid']==os.getuid()and v['port']==PORT
 assert not ROOT.is_symlink()and not DATA.is_symlink();assert sha(DATA/'postgresql.conf')==v['config_sha256'];return v
def ctl(*args):return subprocess.run([str(BIN/'pg_ctl'),'-D',str(DATA),*args],capture_output=True,text=True,timeout=90)
def state():
 r=ctl('status');pidfile=DATA/'postmaster.pid';pid=int(pidfile.read_text().splitlines()[0])if pidfile.exists()else None
 return dict(pg_status=r.returncode,pid=pid,pidfile_exists=pidfile.exists(),status=r.stdout.strip(),remote_free_bytes=__import__('shutil').disk_usage(ROOT).free)
if ACTION=='init':
 assert not ROOT.exists(),'Newisolatedrootrequired;neverreuseunownedcluster'
 assert BIN.is_dir()and all((BIN/p).is_file()for p in('initdb','postgres','pg_ctl'))
 assert __import__('shutil').disk_usage(ROOT.parent if ROOT.parent.exists()else pathlib.Path.home()).free>=10*1024**3
 with socket.socket()as s:s.bind(('127.0.0.1',PORT))
 ROOT.mkdir(parents=True,mode=0o700);os.chmod(ROOT,0o700);(ROOT/'socket').mkdir(mode=0o700)
 secret=dict(user='ttgdeep',password=__import__('secrets').token_hex(32));fd=os.open(ROOT/'auth-secret.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w')as f:json.dump(secret,f)
 pw=ROOT/'init-password';fd=os.open(pw,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w')as f:f.write(secret['password']+'\n')
 with(ROOT/'init.log').open('x')as log:
  r=subprocess.run([str(BIN/'initdb'),'-D',str(DATA),'-U',secret['user'],'--pwfile='+str(pw),'--auth-local=trust','--auth-host=scram-sha-256','--no-locale','--encoding=UTF8'],stdout=log,stderr=subprocess.STDOUT,timeout=90)
 assert r.returncode==0,'Ownedinitdbfailed;preservedinitlog'
 config="\n# Study-owned Dec2 remote PG; allvariants identical\nlisten_addresses='127.0.0.1'\nport=55432\nunix_socket_directories='"+str(ROOT/'socket')+"'\nshared_buffers='64MB'\nmax_connections=30\nmin_wal_size='32MB'\nmax_wal_size='64MB'\nlog_statement='none'\nlogging_collector=off\npassword_encryption='scram-sha-256'\n"
 with(DATA/'postgresql.conf').open('a')as f:f.write(config)
 write(ROOT/'owner.json',dict(owner=OWNER,study='ttg-deep-remote-20261202',root=str(ROOT),uid=os.getuid(),port=PORT,bindir=str(BIN),config_sha256=sha(DATA/'postgresql.conf'),created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
 record('cluster_initialized',port=PORT,config_sha256=sha(DATA/'postgresql.conf'));checked();r=ctl('-l',str(ROOT/'startup.log'),'-w','-t','60','start');assert r.returncode==0,'OwnedPGstartfailed;seeownedstartuplog';s=state();record('cluster_started',**s);print(json.dumps(dict(passed=True,action=ACTION,root=str(ROOT),port=PORT,owner=OWNER,config_sha256=sha(DATA/'postgresql.conf'),**s)))
else:
 checked()
 if ACTION=='credentials':print((ROOT/'auth-secret.json').read_text())
 elif ACTION=='status':print(json.dumps(dict(passed=True,action=ACTION,owner=OWNER,root=str(ROOT),port=PORT,**state())))
 elif ACTION=='stop':
  before=state();assert before['pg_status']in(0,3)
  if before['pg_status']==0:
   r=ctl('-m','fast','-w','-t','60','stop');assert r.returncode==0,'OwnedPGstopfailed'
  after=state();assert after['pg_status']==3 and not after['pidfile_exists'];record('cluster_stopped',before=before,after=after);print(json.dumps(dict(passed=True,action=ACTION,owner=OWNER,before=before,after=after)))
 elif ACTION=='start':
  before=state();assert before['pg_status']==3 and not before['pidfile_exists'];r=ctl('-l',str(ROOT/'startup.log'),'-w','-t','60','start');assert r.returncode==0,'OwnedPGstartfailed';after=state();assert after['pg_status']==0;record('cluster_started',**after);print(json.dumps(dict(passed=True,action=ACTION,owner=OWNER,before=before,after=after)))
 else:raise ValueError('Unsupportedownedaction')
