"""Replace only the checked delivery paths. Archive superseded generated files in jaseci."""
from pathlib import Path
import os,hashlib,json,shutil,sys,tempfile
H=Path(__file__).resolve().parents[3]/'project-notes/measurements/visitweave-atlas-post4-20261222/merged'
P=Path('/home/baichuan/TTG-VLDB')
B=H/'previous-paper'
d=json.loads((H/'paper-targets.json').read_bytes())
A=Path(d['stage'])
assert A==H/'paper-stage1' and P.is_dir() and not B.exists()
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None
mf='evidence/current-four-figures-manifest.json'
old=json.loads((P/mf).read_bytes())
assert sha(P/mf)==json.loads((A/mf).read_bytes())['prior_manifest_sha256']
oldh={f['path']:f['sha256'] for f in old['files']}
keep={x['path']:x['sha256'] for x in json.loads((A/mf).read_bytes())['files']}
changed={x['path']:x for x in d['changes']}
retire={x['path']:x for x in d['archive_previous_outputs']}
assert not retire and all(not k.startswith("scripts/") for k in changed)
for k,h in json.loads((H/'art-inputs.json').read_bytes()).items():assert sha(P/k)==h,k
for p in (A/'scripts').glob('*.py'):assert sha(P/'scripts'/p.name)==sha(p)
assert not set(retire)&(set(changed)|set(keep))
for k,h in oldh.items():assert sha(P/k)==h,k
for k in [*changed,*retire]:
    path=P/k
    assert path.resolve()==path and path.is_relative_to(P) and '..' not in Path(k).parts
    assert k.startswith(('evidence/','figures/')) or k in ('sections/e2e-workflows-table.tex','scripts/plot_large_db_sensitivity.py')
    assert 'menu-20261218' not in k
    if k in changed:
        assert sha(A/k)==changed[k]['sha256'] and sha(path)==changed[k]['old'],k
    else:
        assert k.startswith('evidence/current-large-db/charts/supplemental/')
        assert path.suffix in ('.json','.pdf','.png','.svg') and oldh[k]==retire[k]['sha256'],k
for k,h in keep.items():assert sha((A if k in changed else P)/k)==h,k
B.mkdir(mode=0o700)
for k in sorted(set(oldh)|set(changed)):
    p=P/k
    if p.is_file():
        dst=B/k;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
        assert sha(dst)==sha(p)
shutil.copy2(H/'paper-targets.json',B/'targets.json')
for k in sorted(changed,key=lambda k:k==mf):
    new=A/k;dest=P/k;dest.parent.mkdir(parents=True,exist_ok=True)
    assert sha(dest)==changed[k]['old'] and sha(new)==changed[k]['sha256']
    with tempfile.NamedTemporaryFile(dir=dest.parent,prefix='.visitweave-',delete=False) as tmp:
        tmp.write(new.read_bytes());tmp.flush();os.fsync(tmp.fileno())
    os.chmod(tmp.name,dest.stat().st_mode & 0o777 if dest.exists() else 0o644)
    os.replace(tmp.name,dest)
for k,h in keep.items():assert sha(P/k)==h,k
for k,x in changed.items():assert sha(P/k)==x['sha256']
print('delivered',len(changed),'prior archived',len(retire),'manifest entries verified',len(keep),'backup',B)
