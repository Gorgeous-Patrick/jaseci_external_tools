import ast,copy,hashlib,json,shutil
from pathlib import Path
ROOT=Path('/home/baichuan/jaseci');OWN=Path(__file__).resolve().parent;E=ROOT/'project-notes/measurements'/OWN.name
OLD=ROOT/'reproduction/ttg-recipe-access-map-20261201';PARENT=ROOT/'project-notes/measurements'/OLD.name
def read(p):return json.loads(Path(p).read_text())
def ref(p):p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
assert not E.exists();E.mkdir(parents=True)
for name in ['run.py','storage.py']:(OWN/name).write_text((OLD/name).read_text().replace(OLD.name,OWN.name))
s=(OLD/'serve_coverage.py').read_text()
s=s.replace("if os.environ.get('TTG_RECIPE_TRACE')=='1':","if os.environ.get('TTG_STAGE_MODE')=='heavy':")
s=s.replace("control=start(","if os.environ.get('TTG_STAGE_MODE') in ('stages','heavy'):\n    from stage_probe import Probe\n    import continuation_probe\n    stages=Probe(continuation_probe,Path(os.environ['TTG_PERF_DIR']))\n    stages.install(skip_submit=os.environ.get('TTG_STAGE_MODE')=='heavy');stages.finish_install()\ncontrol=start(")
(OWN/'serve_coverage.py').write_text(s)
s=(OLD/'coverage.py').read_text().replace(OLD.name,OWN.name).replace('recipe-access-map-v1','recipe-stage-cost-v1')
s=s.replace('len(schedule)==1','len(schedule)==9').replace("len({r['trial_id']for r in schedule})==1","len({r['trial_id']for r in schedule})==9")
s=s.replace("[r['repeat']for r in schedule]==[0]", "sorted(r['repeat']for r in schedule)==[0,0,0,1,1,1,2,2,2]")
s=s.replace("and r['timeliness_observer'] and r['app']", "and r['probe_mode']in ('control','stages','heavy') and r['app']")
s=s.replace('planned=1','planned=9').replace('total=1','total=9').replace('Exact1currentcoverage','Exact9stagecomparison').replace('Onlydeclaredcurrent1','Onlydeclared9')
s=s.replace("TTG_RECIPE_TRACE='1'","TTG_RECIPE_TRACE='1' if row['timeliness_observer'] else '0',TTG_STAGE_MODE=row['probe_mode']")
s=s.replace("super().accept_completed(case,cell,name,directory,proof,expected)","stage_paths=list(directory.glob('stage-cost-*.jsonl'))\n  require(bool(stage_paths)==(case['probe_mode']!='control'),'Stage/control trace presence mismatch')\n  if stage_paths:\n   stage=module('_stage_validator',OWN/'stage_probe.py');stage_result=stage.validate(stage_paths)\n   write(self.run_directory/(case['trial_id']+'-stage-check.json'),stage_result)\n  super().accept_completed(case,cell,name,directory,proof,expected)")
s=s.replace("timeliness_traces=[reference(t)for t in directory.glob('recipe-timeliness-*.jsonl')],", "timeliness_traces=[reference(t)for t in directory.glob('recipe-timeliness-*.jsonl')],stage_traces=[reference(t)for t in directory.glob('stage-cost-*.jsonl')],")
(OWN/'coverage.py').write_text(s)
p=copy.deepcopy(read(PARENT/'plan.json'));p['kind']='recipe-stage-cost-v1';p['counts']={'diagnostic':9,'per_regime':3,'HTTP_per_workflow':19}
base=p['schedules']['coverage'][0];schedule=[]
for rep,order in enumerate([['control','stages','heavy'],['stages','heavy','control'],['heavy','control','stages']]):
 for mode in order:
  r=copy.deepcopy(base);r.update(repeat=rep,probe_mode=mode,timeliness_observer=mode=='heavy',trial_id=f'recipe_pantry-smoke-{mode}-{rep}');schedule.append(r)
p['schedules']={'coverage':schedule};p['coverage_release']={'path':str(E/'release.json')};p['parent_plan']=ref(PARENT/'plan.json');p['source']=ref(__file__)
p['scope']='Nine fresh Conservative diagnostics, rotated three regimes x three repeats: common accepted instrumentation only; additional bounded stage wall/threadCPU spans; same spans plus historical full timeliness observer. No policy/runtime/cache changes, no thread prewarming beyond existing production behavior. No old timing pooled.'
source=E/'source-v1';source.mkdir();files=dict(read(p['sources']['path'])['files']);copies=[]
for f in OWN.glob('*.py'):
 ast.parse(f.read_text());r=ref(f);files[r['path']]=r['sha256'];shutil.copyfile(f,source/f.name);copies.append({'live':r,'copy':ref(source/f.name)})
write(source/'sources.json',{'files':files});write(source/'manifest.json',{'copies':copies,'sources':ref(source/'sources.json')})
p['sources']=ref(source/'sources.json');p['source_manifest']=ref(source/'manifest.json');free=shutil.disk_usage(E).free;assert free>5*1024**3;p['storage']['actual_free_bytes']=free
write(E/'plan.json',p);release=read(PARENT/'release.json');release.update(plan=ref(E/'plan.json'),authority='User requests actual breakdown of why background prefetch misses despite fewer round trips; same-runtime stage/observer diagnostic comparison.');write(E/'release.json',release)
print(ref(E/'plan.json'));print('free',free)
