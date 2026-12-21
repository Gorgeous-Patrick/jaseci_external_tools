import os,sys,subprocess,shlex,json,time
import psycopg
from menus import apps,get_source,credentials,read,H
from pathlib import Path
root=os.environ['U']
assert root=='/data/fast/baichuan/visitweave/active/vw-menus-ps-1221a'
action,app=sys.argv[1:]
name,sub=apps[app]
m,k,a,ctx,ops,exp,d=get_source(app)
database,user,pwd=credentials(m)
def remote(cmd):
 argv=['ssh','-o','BatchMode=yes','-o','UpdateHostKeys=no','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=8','clarity1',f'set -eu; umask 077; cd {root}; test "$(hostname -s)" = clarity1; test "$(pwd -P)" = "{root}"; pg=$HOME/.cache/jac/pg/dist/linux-amd64-18.6.0/bin/pg_ctl; data={sub}; '+cmd]
 return subprocess.check_output(argv,text=True,timeout=120).strip()
def receipt(**kw):
 with open(H/'lifecycle.jsonl','a') as f:print(json.dumps(dict(at=time.time(),action=action,app=app,**kw)),file=f)
def connect():
 c=psycopg.connect(dbname=database,user=user,password=pwd,autocommit=True)
 path,ip,ver=c.execute("select current_setting('data_directory'),inet_server_addr(),version()").fetchone()
 assert path==root+'/'+sub and str(ip)=='141.212.48.139' and ver.startswith('PostgreSQL 18.6 ')
 return c
pidfile=H/(app+'.pid')
if action=='start':
 pid=remote('''test ! -e "$data/postmaster.pid"; test -z "$(ss -Hltn 'sport = :55436')"
 "$pg" -D "$data" -l "$PWD/$data.log" -o "-c unix_socket_directories= -c listen_addresses=141.212.48.139 -c log_min_duration_statement=0 -c log_line_prefix=@@%p: -c log_parameter_max_length=0 -c shared_preload_libraries=pg_stat_statements -c pg_stat_statements.track_planning=on" -w start >&2
 head -1 "$data/postmaster.pid"''')
 assert pid.isdigit()
 pidfile.write_text(pid)
 receipt(pid=pid)
 with connect() as c:
  c.execute('create extension if not exists pg_stat_statements')
  size=c.execute("select pg_database_size(current_database()),current_setting('plan_cache_mode'),current_setting('shared_buffers')").fetchone()
  assert 5e9<size[0]<10e9 and size[1]=='auto'
  views={x for x, in c.execute("select viewname from pg_views where viewname like 'vw_menu_%'")}
  assert views==set(read(k/'views.json')['views']),views
  print(app,pid,size,views,flush=True)
  receipt(pid=pid,db=database,configuration=size,views=sorted(views))
elif action=='stop':
 pid=pidfile.read_text()
 assert pid.isdigit()
 out=remote('test "$(head -1 "$data/postmaster.pid")" = '+pid+'''; "$pg" -D "$data" -w -m fast stop; test ! -f "$data/postmaster.pid";test -z "$(ss -Hltn 'sport = :55436')"''')
 receipt(pid=pid,stopped=True)
 print(out)
elif action=='verify':
 with connect() as c:
  anchors=c.execute("select count(*) from anchors").fetchone()[0]
  assert anchors==int(read(m/'verified.json')['db']['rows'])
  ids=list(ctx['mapping'].values())
  types=c.execute("select kind,count(*) from anchors where id=any(%s::uuid[]) or src=any(%s::uuid[]) or dst=any(%s::uuid[]) group by kind",(ids,ids,ids)).fetchall()
  assert dict(types)=={'NodeAnchor':781,'EdgeAnchor':781},types
  receipt(anchors=anchors,selected=types)
  print(app,anchors,types)
elif action=='idle':
 with connect() as c:
  other=c.execute("select count(*) from pg_stat_activity where backend_type='client backend' and pid<>pg_backend_pid()").fetchone()[0]
  receipt(other_clients=other)
  assert other==0
else:raise ValueError(action)
