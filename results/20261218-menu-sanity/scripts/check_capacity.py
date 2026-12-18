"""Run an isolated copy of the boundary test with the measured overlay limit."""
import json
import os
from pathlib import Path
import subprocess

base=Path(__file__).resolve().parent
root=base.parents[1]
study=root/'project-notes/measurements'/base.name
test=root/'jac-ttg/jac/tests/runtimelib/test_ttg_block_wait.py'
out=study/'capacity-32768-v1'
out.mkdir()
src=test.read_text()
assert src.count('range(4096)')==1
(out/'test_overlay.py').write_text(src.replace('range(4096)','range(32768)'))
for tag in ['before','trial2']:
    v=json.loads((study/tag/'version.json').read_bytes())
    runtime=Path(v['environment']['TTG_RUNTIME_SOURCE'])
    assert "len(result['puts']) > 32768:" in (runtime/'jac/jaclang/runtime/ttg_access_plan.py').read_text()
    with (out/(tag+'.log')).open('x') as log:
        subprocess.run(v['launch_argv']+['-m','unittest','test_overlay.BlockWaitTests.test_publication_capacity_and_already_cached'],
                       cwd=out,env=dict(os.environ,**v['environment']),stdout=log,stderr=subprocess.STDOUT,check=True)
