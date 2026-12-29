"""Supervisor for the restored, exclusive menu study. Stop on the first failure."""
import sys,time,subprocess,os,signal,hashlib,json,shutil,math,gzip
from pathlib import Path
from measure_alias import freeze,validate,checked,E,T,log,read,write,j,names,check,cap,stopped,image
def digest(f):
    h=hashlib.sha256()
    for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def compact(work,row):
    # The file-preserving format of newly created raw evidence is .gz.
    # Only this invocation's finalized per-process scratch files are eligible.
    sample=work/row['name']
    assert sample.parent==work and sample.is_dir() and not sample.is_symlink()
    assert read(work/'receipt.json')['passed'] and read(sample/'summary.json')['passed']
    out=[]
    for f in list(sample.rglob('*')):
        assert not f.is_symlink()
        if not f.is_file() or f.stat().st_size<100000 or f.suffix=='.gz' or 'private' in f.parts:continue
        if f.name in ['demands.jsonl','utilization-summary.json']:continue
        ref=j.ref(f)
        compressed=f.with_name(f.name+'.gz')
        with gzip.open(compressed,'xb',compresslevel=2) as dest,f.open('rb') as src:
            shutil.copyfileobj(src,dest,1024*1024)
        with gzip.open(compressed,'rb') as restored:assert digest(restored)==ref['sha256']
        with compressed.open('rb') as src:os.fsync(src.fileno())
        out.append(dict(raw=ref,storage=j.ref(compressed),bytes=f.stat().st_size))
    write(work/'storage.json',out)
    for entry in out:
        f=Path(entry['raw']['path'])
        assert f.is_relative_to(sample) and j.ref(f)==entry['raw']
        f.unlink()
    return sum(e['bytes'] for e in out)
def status(p):
    stats=subprocess.check_output(['ps','-o','pid,ppid,etime,pcpu,rss,stat,comm','-p',str(p.pid),'--ppid',str(p.pid)],text=True)
    avail=int(next(line for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:')).split()[1])*1024
    return dict(ps=stats,available=avail,disk=shutil.disk_usage(E).free)
def main(attempt,prior=None):
    os.umask(0o077)
    assert attempt.isalnum()
    out=E/attempt
    out.mkdir()
    plan=freeze()
    validate(plan)
    path=out/'plan.json'
    rows=plan['schedule'];assert len(rows)==16
    planref=write(path,plan)
    accepted=[];bounds={}
    def admit(record):
        v=checked(record['receipt'])
        assert record['exit']==0 and v['passed'] and v['row']==rows[len(accepted)]
        accepted.append(record)
        if v['row']['stage']=='pilot':
            key=v['row']['kind']
            bounds[key]=max(bounds.get(key,600),math.ceil(4*record['wall']))
    if prior:
        old=read(E/prior/'final.json')
        original=checked(old['plan'])
        assert original['images']==plan['images'] and original['schedule']==rows
        for record in old['accepted']:admit(record)
    assert len({r['name']for r in rows})==len(rows)
    start=time.time()
    index=dict(launch=sys.argv,pid=os.getpid(),start=start,accepted=accepted,plan=planref,passed=False,prior=prior,carried=len(accepted))
    try:
        for idx in range(len(accepted),len(rows)):
            row=rows[idx]
            check()
            deadline=bounds.get(row['kind'],600) if row['stage']=='main' else 600
            work=out/f'{idx:03d}';work.mkdir()
            cmd=[sys.executable,'-B',str(T/'measure_alias.py'),str(path),str(idx),str(work),str(deadline)]
            st=time.monotonic()
            with (work/'client.log').open('xb') as dest:
                p=subprocess.Popen(cmd,stdout=dest,stderr=subprocess.STDOUT)
                rec=dict(index=idx,cmd=cmd,pid=p.pid,log=str(dest.name),start=time.time(),deadline=deadline)
                write(work/'launch.json',rec)
                while p.poll() is None:
                    try:
                        p.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        try:info=status(p)
                        except subprocess.CalledProcessError:
                            if p.poll() is not None:break
                            raise
                        with (work/'monitor.jsonl').open('a')as m:print(json.dumps(dict(ts=time.time(),**info)),file=m)
                        if info['available']<2*1024**3 or info['disk']<3*1024**3 or time.monotonic()-st>deadline+120:
                            if p.poll() is None:p.terminate()
                            p.wait(timeout=180)
                            raise RuntimeError('guard triggered; preserve attempt')
            rec.update(exit=p.returncode,wall=time.monotonic()-st)
            write(work/'exit.json',rec)
            if p.returncode:raise RuntimeError('Cell failed: '+str(dest.name))
            ref=j.ref(work/'receipt.json')
            compact(work,row)
            rec.update(receipt=ref,storage=j.ref(work/'storage.json'))
            admit(rec)
            write(work/'accepted.json',rec)
            log(accepted=len(accepted),of=len(rows),name=row['name'],seconds=round(rec['wall'],2),
                free=shutil.disk_usage(E).free)
        validate(plan)
        index['status']=[stopped(image.RestoredRemote(E/a/'owner')) for a in names]
        index['passed']=len(accepted)==len(rows)
    finally:
        index.update(end=time.time(),bounds=bounds)
        write(out/'final.json',index)
        log(attempt=attempt,passed=index['passed'],total=len(accepted))
if __name__=='__main__':main(*sys.argv[1:])
