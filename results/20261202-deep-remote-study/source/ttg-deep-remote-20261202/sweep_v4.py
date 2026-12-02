"""Sequential fixed inventory controller; saved metrics export belongs to the report owner."""
import argparse,datetime,gzip,hashlib,json,shutil,subprocess,sys
from pathlib import Path
from runner_v4 import E,ROOT,OWN,ref,write,rpc,cleanup_templates

def checked(r):assert ref(r['path'])==r;return Path(r['path'])
def read(p):return json.loads(Path(p).read_text())
def primary_budget(plan,case,correctness):
    accepted=[r for r in correctness['rows']if r['status']=='accepted'];retained=[];peaks=[]
    for row in accepted:
        directory=checked(row['summary']).parent
        sizes=[p.stat().st_size for p in directory.iterdir()if p.is_file()]
        retained.append(sum(sizes));mapping=read(directory/'lossless-map.json')
        peaks.append(sum(m['original_bytes']for m in mapping)+sum(sizes))
    # Six fresh samples/policy, observed per-policy retention;50% uncertainty+one observed rawpeak+512MiB reserve.
    forecast=sum(retained)*6;uncertainty=(forecast+1)//2;peak=max(peaks,default=0);reserve=512*1024**2
    local=shutil.disk_usage(ROOT).free;remote=rpc('status',plan['remote_owner'])['remote_free_bytes']
    residual=local-forecast-uncertainty-peak-reserve
    return dict(passed=residual>=plan['guards']['local_between_bytes']and local>=plan['guards']['local_start_bytes']and remote>=plan['guards']['remote_start_bytes'],
        forecast_method='sum observed per-policy retained sizes x6 +50%uncertainty +max observed original/rawpeak +512MiB reserve',
        accepted_variants=[r['variant']for r in accepted],retained_per_policy=retained,forecast_bytes=forecast,uncertainty_bytes=uncertainty,peak_bytes=peak,reserve_bytes=reserve,
        local_free_bytes=local,remote_free_bytes=remote,forecast_local_residual_bytes=residual,between_floor=plan['guards']['local_between_bytes'])

def run(plan_path,output):
    plan_path=Path(plan_path).resolve();plan=read(plan_path);output=Path(output).resolve();assert output.is_relative_to(E)and not output.exists();output.mkdir(parents=True)
    receipt=dict(passed=False,status='running',plan=ref(plan_path),started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),stages=[],terminal_inventory=[c for c in plan['cases']if c['status']=='invalid_fixture'])
    write(output/'index.json',receipt)
    try:
        # Complete all remaining correctness before primary. No unsupported/slow-case removal.
        for stage in('correctness','primary'):
            for case in plan['cases']:
                if case['status']!='planned':continue
                key=case['key'];carry=plan.get('correctness_carry',{}).get(key)
                if stage=='correctness'and carry:
                    receipt['stages'].append(dict(case=key,stage=stage,status='accepted_carry_correctness_ONLY',index=carry['index']));continue
                correctness_path=checked(carry['index'])if carry else E/'correctness-v4'/key/'index.json'
                if stage=='primary':
                    correctness=read(correctness_path);assert correctness['status']=='complete'and correctness['source_after_passed']
                    budget=primary_budget(plan,case,correctness);write(output/(key+'-primary-budget.json'),budget)
                    assert budget['passed'],'Actual per-policy primary capacity forecast failed: '+key
                directory=E/('correctness-v4'if stage=='correctness'else'primary-v4')/key
                command=[sys.executable,'-B',str(OWN/'runner_v4.py'),'--plan',str(plan_path),'--case',key,'--stage',stage,'--output',str(directory)]
                logpath=output/(stage+'-'+key+'.log')
                with logpath.open('x')as log:process=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT)
                item=dict(case=key,stage=stage,exit_code=process.returncode,log=ref(logpath))
                if(directory/'index.json').exists():item['index']=ref(directory/'index.json')
                receipt['stages'].append(item);write(output/'index.json',receipt)
                assert process.returncode==0,'Infrastructure/integrity stage failure; first evidence retained: '+key
                index=read(directory/'index.json');assert index['status']=='complete'and index['source_after_passed']
                print(json.dumps(dict(case=key,stage=stage,rows=len(index['rows']),accepted=sum(r['passed']for r in index['rows']),terminal_business=sum(not r['passed']for r in index['rows']))),flush=True)
        cleanup_templates(plan_path);receipt.update(passed=True,status='complete',finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    except BaseException as error:receipt.update(status='failed',error=type(error).__name__+': '+str(error));raise
    finally:write(output/'index.json',receipt)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();run(a.plan,a.output)
