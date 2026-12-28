"""Immutable input coordinates. No native imports or database activity."""
import csv, json, hashlib
from pathlib import Path
X=Path(__file__).resolve().parent
R=X.parent; W=R.parent; M=W/'project-notes/measurements'; Y=M/X.name
A=R/'visitweave-atlas-post4-20261222'; D=M/'visitweave-full-20261228'; F=R/D.name
H=M/'visitweave-full-20261228'
B=R/'visitweave-js-baseline-parity-20261212'
L=R/'visitweave-large-db-external-20261216'
STAGE=Path('/dev/shm')/X.name
def js(p):return json.loads(Path(p).read_bytes())
def save(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x') as f:json.dump(v,f,indent=2,ensure_ascii=False)
def ref(p):return dict(path=str(p),sha256=hashlib.sha256(Path(p).read_bytes()).hexdigest())
def items():
    return [i for i in js(D/'remaining-v5.json')['items'] if i['mode']=='sequelize_original']
def target(app,rep,stage):
    row,=[i for i in items() if i['app']==app and i['stage']==stage and i['cell']['repeat']==rep]
    return row
sizes={r['app']:r for r in csv.DictReader((H/'workloads.csv').open())}
lock=js(X/'lock.json')
assert len(items())==74 and sizes.keys()==lock.keys()
def portfiles(app):
    files=[]
    for f,sha in lock[app]['files'].items():
        p=X/'ports'/app/f
        assert ref(p)['sha256']==sha
        files.append(p)
    return files
