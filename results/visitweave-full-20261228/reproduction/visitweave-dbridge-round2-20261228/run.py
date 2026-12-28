import sys,os,fcntl,time,traceback
from layout import *
sys.path.insert(0,str(F))
import binding,batch_v3 as bat
assert Path(binding.__file__)==F/'binding.py'
binding.STAGE=bat.STAGE=STAGE
def single(app,arm,rep,tag):
    work=STAGE/tag;job=Y/'jobs'/tag
    if (job/'done.json').exists():return
    assert app in sizes and tag.replace('-','').isalnum()
    job.mkdir(parents=True);work.mkdir()
    print(time.ctime(),tag,app,arm,rep,flush=True)
    bat.supervise(job,[sys.executable,'-Bu',str(X/'cell.py'),app,arm,str(rep),tag],work)
    proof=bat.roll.archive(work/'index-final.json',job/'archive',release=True)
    v=js(job/'measurement.json')
    save(job/'done.json',dict(verified=ref(job/'archive/verified.json'),measurement=ref(job/'measurement.json')))
    print('ok',tag,round(v['phases']['evaluation']['mean_per_workflow']['all_protocol_union_ms'],3),flush=True)
if __name__=='__main__':
    os.umask(0o077)
    STAGE.mkdir(exist_ok=True,mode=0o700)
    bat.H=Y
    guard=(Y/'serial.lock').open('a')
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for job in sys.argv[1:]:
        try:single(*job.split(':'))
        except Exception:
            traceback.print_exc()
            print('preserved',job,flush=True)
            raise
