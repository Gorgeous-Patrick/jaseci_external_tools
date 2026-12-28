"""Apply the Dec24 Fig4 invocation-key correction only to this run's new traces."""
from pathlib import Path
import csv,shutil,hashlib,json
import replay
here=Path(__file__).resolve().parent
base=here.parents[2]/'project-notes/measurements'/here.parent.name
src=base/'results-s4/graph'
assert hashlib.sha256((here/'replay.py').read_bytes()).hexdigest()=='a36527a20804a0b9638dee44949e6e0d0e4fc1512acd75fb1874c4f1bec62f4b'
out=base/'graph-counts'
if not out.exists():
    out.mkdir()
    for f in ['input.jsonl.gz','additional-probes.json']:
        shutil.copyfile(src/f,out/f)
    replay.main(out,True)
replay.main(out,False)
def load(path):
    return list(csv.DictReader((path/'graph-counts.csv').open()))
diff={}
for a,b in zip(load(src),load(out),strict=True):
    app=a['app']
    old,new=map(int,[a.pop('within_call'),b.pop('within_call')])
    assert a==b and old>=new
    if old!=new:diff[app]=[old,new]
print('Only within_call changes: prior contiguous -> corrected invocation',diff)
