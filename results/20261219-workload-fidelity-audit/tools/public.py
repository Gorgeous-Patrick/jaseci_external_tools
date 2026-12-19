import json,sys,subprocess,concurrent.futures
from pathlib import Path
a=Path(__file__).resolve().parents[1]
def load(t):
 key,path=t.split(':',1)
 b=json.loads((a/'evidence/bindings.json').read_bytes())[key]
 repo,rev=b['repo'],b['commit']; assert '..' not in path and not path.startswith('/')
 if path=='tree':
  dest=a/'tools'/(key+'.tree.json');url=f'https://api.github.com/repos/{repo}/git/trees/{rev}?recursive=1'
 else:
  dest=a/'upstream'/key/path;url=f'https://raw.githubusercontent.com/{repo}/{rev}/{path}'
 dest.parent.mkdir(parents=True,exist_ok=True)
 try:
  data=subprocess.check_output(['curl','--max-time','32','--retry','1','-fsSL',url])
  if not dest.exists():dest.write_bytes(data)
  else:assert dest.read_bytes().rstrip()==data.rstrip()
  print(key,dest.name,len(data),flush=True)
 except Exception as e:print('ERROR',t,str(e)[:60])
with concurrent.futures.ThreadPoolExecutor(5) as pool:list(pool.map(load,sys.argv[1:]))
