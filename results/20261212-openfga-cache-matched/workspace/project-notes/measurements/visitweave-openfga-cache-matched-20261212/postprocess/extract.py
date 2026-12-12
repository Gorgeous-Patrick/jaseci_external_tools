"""Run read-only reduction on clarity1; never starts a database or extracts archives."""
import argparse,hashlib,json,shlex,subprocess,sys,time
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'reproduction/visitweave-openfga-cache-matched-20261212'))
from remote_owned import ssh
p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path);args=p.parse_args();args.output.mkdir(parents=True,exist_ok=False)
E=ROOT/'project-notes/measurements/visitweave-openfga-cache-matched-20261212'
index=E/'completed-cell-index.json';rows=json.loads(index.read_text());assert rows['passed']
selected=[]
for r in rows['cells']:
    if r['stage']!='main':continue
    mp=Path(r['member_map']['path']);assert hashlib.sha256(mp.read_bytes()).hexdigest()==r['member_map']['sha256']
    m=json.loads(mp.read_text());selected.append(dict(app=r['app'],cell=r['cell'],summary_archive=r['summary_archive'],wire_members=[x for x in m['members']if x['member'].startswith('live-wire-2-') and x['member'].endswith(('.api.jsonl','.batch.jsonl'))]))
assert len(selected)==12
(args.output/'input-specs.json').write_text(json.dumps(selected,indent=2))
code=(HERE/'extract_remote.py').read_text()
with (args.output/'exchanges.jsonl').open('x')as out,(args.output/'stderr.log').open('x')as err:
    proc=subprocess.Popen(ssh()+[shlex.join(['python3','-c',code])],stdin=subprocess.PIPE,stdout=out,stderr=err,text=True)
    (args.output/'start.json').write_text(json.dumps(dict(pid=proc.pid,started=time.time(),cells=len(selected),index_sha256=hashlib.sha256(index.read_bytes()).hexdigest(),extractor_sha256=hashlib.sha256(code.encode()).hexdigest())))
    try:proc.communicate(json.dumps(selected),timeout=1200)
    except BaseException:proc.kill();proc.wait();raise
    assert proc.returncode==0,'See preserved stderr.log'
assert sum(1 for _ in (args.output/'exchanges.jsonl').open())==12
(args.output/'completed.json').write_text(json.dumps(dict(passed=True,cells=12,exit_code=proc.returncode,finished=time.time())))
print(json.dumps(dict(passed=True,cells=12,output=str(args.output))))
