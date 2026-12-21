"""Log only, outside timed paths. Business connections use the direct PG IP."""
import os,subprocess,sys,shlex,atexit
from pathlib import Path
script="""import sys,os
from pathlib import Path
root=Path('/data/fast/baichuan/visitweave/active/vw-menus-ps-1221a')
assert (root/'SUBDIR/postmaster.pid').read_text().splitlines()[0]=='OWNPID'
f=(root/'SUBDIR.log').open('rb')
for ln in sys.stdin:
    if ln.strip()=='mark':
        f.seek(0,2);print(f.tell(),flush=True)
    else:
        assert int(ln)==f.tell()
        b=f.read()
        print(len(b),flush=True)
        sys.stdout.buffer.write(b)
        sys.stdout.buffer.flush()
"""
script=script.replace('SUBDIR',os.environ['DBDIR']).replace('OWNPID',os.environ['OWNPID'])
p=None
def mark():
    global p
    if p is None:
        p=subprocess.Popen(['ssh','-o','BatchMode=yes','-o','UpdateHostKeys=no','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=8','clarity1',shlex.join(['python3','-u','-c',script])],stdin=-1,stdout=-1)
    p.stdin.write(b'mark\n');p.stdin.flush()
    return int(p.stdout.readline())
def read(start,log):
    p.stdin.write(str(start).encode()+b'\n');p.stdin.flush()
    n=int(p.stdout.readline())
    b=p.stdout.read(n)
    assert n==len(b)>0
    with log.open('ab') as f:
        a=f.tell()
        f.write(b)
    return a,a+n,b
@atexit.register
def close():
    if p is not None:
        p.stdin.close()
        assert p.wait(timeout=10)==0
