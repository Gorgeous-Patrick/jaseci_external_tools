from pathlib import Path
import sys,json,hashlib,shutil
Z=Path(__file__).resolve().parent
W=Z.parents[1]
H=W/'project-notes/measurements'/Z.name
RT=H/'snapshot'
src=Path('/tmp/visitweave-typo3-short-20261220/short/after/runtime.json')
sys.path.insert(0,str(Z.parent/'visitweave-large-db-study-20261216'))
from seed_case_v2 import ref,write
v=json.loads(src.read_text())
files=[]
for x in v['files']:
    p=Path(x['path']); assert ref(p)==x
    rel=p.relative_to(v['root'])
    dest=RT/rel
    dest.parent.mkdir(exist_ok=True,parents=True)
    assert not dest.exists()
    shutil.copy2(p,dest)
    files.append(ref(dest))
assert len(files)==2306
write(RT/'files.json',files)
for k in ('cache-runtime','cache-compiler'):(H/k).mkdir()
