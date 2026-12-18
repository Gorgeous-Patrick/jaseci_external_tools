import sys,time,os,signal,traceback
import study as s
import diagnostic as d
os.umask(0o077)
d.install()
s.signal.signal(signal.SIGALRM,s.interrupt)
s.signal.signal(signal.SIGTERM,s.interrupt)
s.log(launch=sys.argv)
try:
    if sys.argv[1]=='main':
        s.run('e2e')
        s.run('dbtime')
    else:s.run(sys.argv[1])
except BaseException as e:
    signal.alarm(0)
    s.log(error=str(e)[:300],trace=traceback.format_exc()[-1400:])
    if hasattr(s,'remote'):s.log(stopped=s.remote.rpc('stop'))
    raise
s.log(finished=True)
