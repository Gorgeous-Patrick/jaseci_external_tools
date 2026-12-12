"""Source/resource binding for the OpenFGA request-cache matched comparison."""
import ast,datetime,hashlib,json,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
OLD=HERE
E=ROOT/'project-notes/measurements/visitweave-openfga-cache-matched-20261212'
OUT=E/'run-v1';OUT.mkdir(exist_ok=False)
import jac_side
from remote_owned import ssh

def ref(p):
 p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
apps=['openfga_check']
parent=ROOT/'project-notes/measurements/visitweave-reformulator-suite-20261211/run-v1/source/plan.json'
runtime=json.loads(parent.read_text());freeze=json.loads(Path(runtime['source_freeze']['path']).read_text())
files=set(HERE.glob('*.py'))|set((HERE/'js').glob('*.js'))
for row in freeze['files']:
 for key in ('live','snapshot'):
  assert ref(row[key]['path'])==row[key];files.add(Path(row[key]['path']))
files.update([parent,Path(runtime['source_freeze']['path']),Path(runtime['sources']['path'])])
support=json.loads(Path(runtime['sources']['path']).read_text())
for row in support['files']:
 p=Path(row['actual']['path']);assert ref(p)==row['actual'];files.add(p)
for app in apps:
 selection=OLD/'selections'/(app+'.json');files.add(selection)
 row=json.loads(selection.read_text());assert row['original_semantics_passed']
 for directory in (Path(row['original_directory']),Path(row['generated_directory'])):
  files.update(directory.rglob('*.js'));files.update(directory.glob('*.py'));files.update(directory.glob('*.sql'))
 files.add(Path(row['tool_manifest']))
files.update((OLD/'ports/deep').glob('*.py'))
for p in HERE.glob('*.py'):ast.parse(p.read_text())
a=jac_side.mode_settings('adaptive');b=jac_side.mode_settings('adaptive-wait')
assert {k for k in a if a[k]!=b[k]}=={'ttg_block_wait'} and not a['ttg_block_wait'] and b['ttg_block_wait']
local=shutil.disk_usage(ROOT).free
assert local>2*1024**3+1024**3,'Need 2GiB floor plus1GiB prospective rolling capture/cache/proof'
r=subprocess.run(ssh()+['python3 -'],input="import shutil,json;print(json.dumps({'free_bytes':shutil.disk_usage('/home/baichuan').free}))",text=True,capture_output=True,timeout=30)
assert r.returncode==0,r.stderr
remote=json.loads(r.stdout);assert remote['free_bytes']>15*1024**3,'10GiB floor+2GiB archives+3GiB prospective PG'
source=[ref(p)for p in sorted(files)]
write(OUT/'source-manifest.json',dict(files=source,source_start_passed=True))
plan=dict(study=HERE.name,created=datetime.datetime.now(datetime.timezone.utc).isoformat(),apps=apps,case_scale='larger',fixture_seed=42,
 arms=['sequelize','reformulator','jac-off','jac-adaptive-wait'],generated_transformation_changed=False,
 main=dict(cells=12,workflows=132,http=528,cold=1,warmup=2,evaluation=8,repeats=3),pilot=dict(cells=4,workflows=16,http=64,cold=1,warmup=1,evaluation=2,repeats=1),
 runtime_plan=ref(parent),source_manifest=ref(OUT/'source-manifest.json'),prior_plan=ref(ROOT/'project-notes/measurements/visitweave-reformulator-wait-suite-20261212/run-v1/plan.json'),wait_settings=b,
 resources=dict(local_free=local,local_floor=2*1024**3,raw_cell_cap=512*1024**2,archive_cell_cap=128*1024**2,prospective_cache_proof_misc=384*1024**2,
 remote_free=remote['free_bytes'],remote_archive_cap=2*1024**3,remote_free_floor=10*1024**3,remote_PG_planning_allowance=3*1024**3,
 host_available_floor=2*1024**3,rolling_archive=True,old_data_untouched=True),
 retention='Full remote lossless member readback and independent archive readback SHA, external map/journal before releasing only new successful public cell duplicates. Private/failed/old data retained.',
 native_ready=True,apps_launched=False)
write(OUT/'plan.json',plan)
argv=[sys.executable,'-B',str(HERE/'run_suite.py'),'--output',str(OUT/'native'),'--plan',str(parent)]
for app in apps:argv+=['--app',app]
write(OUT/'launch.json',dict(argv=argv,plan=ref(OUT/'plan.json')))
print(json.dumps(dict(passed=True,plan=ref(OUT/'plan.json'),source_files=len(source),local_free=local,remote_free=remote['free_bytes'],apps_launched=False)))
