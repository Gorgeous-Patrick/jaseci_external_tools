"""Archive only new successful closed cells; release only verified redundant public bytes.
All archive work occurs after the controller's measured cell phase. Private files
are excluded before hashing; failed cells, partial archives and old data remain.
"""
import hashlib,json,os,selectors,shlex,stat,subprocess,tarfile,time,uuid
from pathlib import Path
STUDY='visitweave-openfga-cache-matched-20261212'
HERE=Path(__file__).resolve().parent
LOCAL_BASE=HERE.parents[1]/'project-notes/measurements'/STUDY
MAX_RAW=512*1024**2
MAX_ARCHIVE=128*1024**2
TRANSFER_TIMEOUT=180


def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for block in iter(lambda:f.read(1024**2),b''):h.update(block)
 return h.hexdigest()


def ref(path):
 p=Path(path);return dict(path=str(p),sha256=sha(p),bytes=p.stat().st_size)


def syncdir(path):
 fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
 try:os.fsync(fd)
 finally:os.close(fd)


def write_new(path,value):
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w') as f:
  json.dump(value,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
 syncdir(Path(path).parent)


def public_files(sample):
 found=[]
 for root,dirs,names in os.walk(sample,followlinks=False):
  root=Path(root)
  for name in dirs+names:
   p=root/name
   assert not p.is_symlink(),'No symlinks allowed in new capture namespace'
  dirs[:]=[d for d in dirs if d!='private']
  for name in names:
   p=root/name
   if name in ('credentials.json','auth-secret.json'):continue
   assert stat.S_ISREG(p.stat().st_mode)
   found.append(p)
 assert sum(p.stat().st_size for p in found)<=MAX_RAW,'Raw public cell exceeded bound; preserve all'
 return sorted(found)


def stopped(remote):
 state=remote.rpc('status',record=False)
 assert state['pg_status']==3 and not state['pidfile_exists'],'Owned PG must remain stopped'
 return state


def remote_args(remote,action,name,archive):
 from remote_owned import ssh
 r=remote.reservation
 source=(HERE/'archive_agent.py').read_text()
 return ssh()+[shlex.join(['python3','-c',source,action,r['owner'],r['remote_root'],name,archive['sha256'],str(archive['bytes'])])]


def remote_json(remote,action,name,archive,*,input_file=None,payload=None):
 args=remote_args(remote,action,name,archive)
 if input_file is not None:
  with Path(input_file).open('rb') as stream:
   result=subprocess.run(args,stdin=stream,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=TRANSFER_TIMEOUT)
 else:result=subprocess.run(args,input=json.dumps(payload).encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=TRANSFER_TIMEOUT)
 if result.returncode:raise RuntimeError('Archive '+action+' failed: '+result.stderr.decode(errors='replace')[-4000:])
 value=json.loads(result.stdout);assert value['passed']
 return value


def remote_download_sha(remote,name,archive,check=None):
 process=subprocess.Popen(remote_args(remote,'download',name,archive),stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
 start=time.monotonic();h=hashlib.sha256();size=0;errors=bytearray()
 try:
  with selectors.DefaultSelector() as selector:
   selector.register(process.stdout,selectors.EVENT_READ,'out');selector.register(process.stderr,selectors.EVENT_READ,'err')
   while selector.get_map():
    if check:check()
    if time.monotonic()-start>TRANSFER_TIMEOUT:raise TimeoutError('Independent archive readback timed out')
    for key,_ in selector.select(.5):
     block=os.read(key.fileobj.fileno(),1024**2)
     if not block:selector.unregister(key.fileobj);continue
     if key.data=='out':
      size+=len(block);assert size<=archive['bytes'];h.update(block)
     else:
      errors.extend(block);assert len(errors)<=65536,'Archive agent stderr overflow'
  assert process.wait(timeout=10)==0,errors.decode(errors='replace')
  assert size==archive['bytes'] and h.hexdigest()==archive['sha256']
  return dict(passed=True,bytes=size,sha256=h.hexdigest(),independent_ssh_readback=True)
 finally:
  if process.poll() is None:process.kill();process.wait(timeout=10)
  process.stdout.close();process.stderr.close()


class BoundedWriter:
 def __init__(self,file):self.file=file;self.bytes=0
 def write(self,data):
  assert self.bytes+len(data)<=MAX_ARCHIVE,'Compressed archive cap; preserve originals/partial'
  n=self.file.write(data);self.bytes+=n;return n
 def tell(self):return self.file.tell()
 def flush(self):return self.file.flush()


def preserve_cell(sample,remote,external_dir,*,check=None):
 started=time.monotonic();sample=Path(sample);external=Path(external_dir)
 assert not sample.is_symlink() and not external.is_symlink()
 sample=sample.resolve();external=external.resolve()
 assert sample.is_relative_to(LOCAL_BASE) and sample.name.startswith('formal-cell-') and sample.is_dir()
 assert external.is_relative_to(LOCAL_BASE) and not external.is_relative_to(sample) and not external.exists()
 r=remote.reservation;owner=r['owner'];assert str(uuid.UUID(owner))==owner and r['study']==STUDY
 expected_root='/home/baichuan/.local/share/'+STUDY+'-'+owner[:8]
 assert r['remote_root']==expected_root
 if check:check()
 # Exclusions/symlink validation precede the first hash of any sample file.
 files=public_files(sample)
 summary_path=sample/'summary.json';assert summary_path in files
 summary=json.loads(summary_path.read_text())
 assert summary['passed'] and summary['native_and_physical_oracles_passed']
 assert summary.get('cleanup_errors',[])==[]
 assert summary['stopped'].get('passed',True)
 state=summary['stopped'].get('after',summary['stopped'])
 assert state['pg_status']==3 and not state['pidfile_exists']
 stopped(remote)
 records=[dict(original_path=str(p),member=str(p.relative_to(sample)),sha256=sha(p),bytes=p.stat().st_size)for p in files]
 external.mkdir(parents=True,mode=0o700);syncdir(external.parent)
 write_new(external/'member-map.json',dict(study=STUDY,owner=owner,sample=str(sample),members=records))
 archive_name=sample.name+'-'+uuid.uuid4().hex+'.tar.gz';tar_path=external/archive_name
 with tar_path.open('xb') as file:
  writer=BoundedWriter(file)
  with tarfile.open(fileobj=writer,mode='w:gz',compresslevel=3) as tar:
   for row in records:
    if check:check()
    tar.add(row['original_path'],arcname=row['member'],recursive=False)
  file.flush();os.fsync(file.fileno())
 archive=ref(tar_path);assert archive['bytes']<=MAX_ARCHIVE
 if check:check()
 upload=remote_json(remote,'upload',archive_name,archive,input_file=tar_path)
 assert (upload['owner'],upload['path'],upload['sha256'],upload['bytes'])==(owner,expected_root+'/archives/'+archive_name,archive['sha256'],archive['bytes'])
 if check:check()
 verified=remote_json(remote,'verify',archive_name,archive,payload=records)
 assert verified['full_member_readback'] and verified['member_count']==len(records)
 assert (verified['owner'],verified['path'],verified['sha256'],verified['bytes'])==(owner,upload['path'],archive['sha256'],archive['bytes'])
 download=remote_download_sha(remote,archive_name,archive,check)
 archive_ref=dict(remote_path=upload['path'],owner=owner,sha256=archive['sha256'],bytes=archive['bytes'])
 summary_row=next(row for row in records if row['member']=='summary.json')
 summary_archive=dict(archive=archive_ref,**summary_row)
 phases={}
 for workflow in summary['workflows']:
  phase=workflow['phase'];counts=phases.setdefault(phase,dict(workflows=0,business_requests=0))
  counts['workflows']+=1;counts['business_requests']+=len(workflow['business_requests'])
 status=dict(passed=True,arm=summary.get('arm'),cell=summary.get('cell'),database=summary.get('database'),
  phases=phases,workflow_count=len(summary['workflows']),business_pid=summary.get('business_pid'),
  summary_archive=summary_archive,member_map=ref(external/'member-map.json'),
  stopped=summary['stopped'],cleanup_errors=[],source=summary.get('source'),
  meaning='Compact success/count receipt; full original summary and all public evidence retained losslessly in remote archive')
 status_path=sample/'summary-status.json';assert status_path not in files
 write_new(status_path,status)
 # Recheck every original before first unlink; no partial acceptance on mutation.
 if check:check()
 stopped(remote)
 assert public_files(sample)==sorted(files+[status_path]),'Capture files changed after close'
 for row in records:
  p=Path(row['original_path']);assert not p.is_symlink() and p.is_relative_to(sample)
  assert p.stat().st_size==row['bytes'] and sha(p)==row['sha256'],'Original mutated; preserve all'
 receipt=dict(passed=True,study=STUDY,owner=owner,sample=str(sample),archive=archive_ref,
  member_map=ref(external/'member-map.json'),summary_archive=summary_archive,status=ref(status_path),
  remote_upload=upload,remote_full_readback=verified,independent_download=download,
  public_bytes=sum(row['bytes']for row in records),release_paths=[row['original_path']for row in records],
  local_archive=archive,started_monotonic=started,utc=time.time(),
  source={name:ref(HERE/name)for name in ('archive_cell.py','archive_agent.py')})
 journal=external/'verified-before-release.json';write_new(journal,receipt)
 syncdir(sample);syncdir(external);syncdir(external.parent)
 for row in records:
  p=Path(row['original_path']);assert not p.is_symlink() and sha(p)==row['sha256'];p.unlink()
 # Local duplicate archive is removed last, after durable external restoration refs.
 assert sha(tar_path)==archive['sha256'];tar_path.unlink();syncdir(external);syncdir(sample)
 receipt['journal']=ref(journal);receipt['released_bytes']=receipt['public_bytes']+archive['bytes']
 receipt['archive_elapsed_seconds']=time.monotonic()-started
 write_new(external/'release-completed.json',receipt)
 return receipt
