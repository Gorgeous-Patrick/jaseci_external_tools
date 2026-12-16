import json,os,sys
from pathlib import Path
from urllib.parse import quote
from jaclang.data.store import PgStore,ConnInfo
cfg=json.loads(Path(os.environ['RW_CONNECTION']).read_text());db=os.environ['RW_DATABASE']
assert db.startswith('vwrw_') and db.replace('_','').isalnum()
store=PgStore(conninfo=ConnInfo(**cfg),use_pool=False)
try:
 if os.environ.get('RW_EXISTING')=='1':
  assert (db,) in store.rows('SELECT datname FROM pg_database',{})
 else:store.rows('CREATE DATABASE '+db,{})
finally:store.close()
os.environ['JAC_DB_URL']='postgresql://'+quote(cfg['user'],safe='')+':'+quote(cfg['password'],safe='')+'@'+cfg['host']+':'+str(cfg['port'])+'/'+db
sys.path.insert(0,str(Path(__file__).resolve().parent))
from jaclang.cli.cli_boot import start_cli
sys.argv=['jac','run',str(Path(os.environ['RW_PROJECT'])/'bench.jac')]
start_cli()
