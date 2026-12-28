from layout import *
import shutil,sys,subprocess
assert __debug__
assert js(D/'supp-fold-1/complete.json')['passed']
base=D/'checked-inputs'
for source,folder in [('all21','results'),('supp-fold-1','supplemental')]:
    for fn in (['dbtime-process.csv','exchanges-process.csv'] if folder=='results' else ['process.csv']):
        src=D/source/fn
        p=base/folder/fn
        p.parent.mkdir(parents=True,exist_ok=True)
        if not p.exists():shutil.copyfile(src,p)
        assert src.read_bytes()==p.read_bytes()
for tool in ['emit.py','extra.py','describe.py']:
    subprocess.run([sys.executable,'-B',str(X/tool)],check=True)
where=Y/'deliverable'
subprocess.run([sys.executable,'-B',str(where/'combine.py')],check=True)
subprocess.run(['sha256sum','-c','SHA256SUMS'],cwd=where,check=True)
