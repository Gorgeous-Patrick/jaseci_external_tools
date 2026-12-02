"""Actual frozen FT imports plus handshake PID and static worker delta checks; no DB."""
import ast,hashlib,json,os,struct,sys
from pathlib import Path
from unittest.mock import MagicMock,patch
import jaclang
from jaclang.data import pgwire
from jaclang.runtime import ttg_access_plan as bg
assert sys._is_gil_enabled()is False and bg.background_pool_state()=={}
m=json.loads(Path(os.environ['TTG_OVERLAY_MANIFEST']).read_text());root=Path(m['root'])
assert Path(bg.__file__).resolve()==root/'jac/jaclang/runtime/ttg_access_plan.py'
assert hashlib.sha256(Path(bg.__file__).read_bytes()).hexdigest()==m['files']['jac/jaclang/runtime/ttg_access_plan.py']
with patch.object(pgwire.PgWireConnection,'_connect_socket'),patch.object(pgwire.PgWireConnection,'_startup'):
 c=pgwire.PgWireConnection(user='fake')
c._sock=MagicMock()
with patch.object(pgwire.PgWireConnection,'_read_message',side_effect=[('K',struct.pack('!ii',12345,6789)),('Z',b'I')]):c._startup()
assert c.backend_pid==12345 and c._sock.sendall.call_count==1
src=Path(bg.__file__).read_text();node=next(n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef)and n.name=='_background_work');worker=ast.get_source_segment(src,node)
if m['experimental_four_command_removal']:
 for phrase in ("SET LOCAL lock_timeout",'SET TRANSACTION READ ONLY','SET TRANSACTION SNAPSHOT','SELECT pg_backend_pid()'):assert phrase not in worker
 assert "setup = [(f'BEGIN {isolation.value}', {})]"in worker
 assert 'reader._main().backend_pid'in worker and 'EXPERIMENT_NO_SNAPSHOT_IMPORT'in worker
else:
 for phrase in ("SET LOCAL lock_timeout",'SET TRANSACTION READ ONLY','SET TRANSACTION SNAPSHOT','SELECT pg_backend_pid()'):assert phrase in worker
print(json.dumps({'passed':True,'removed':m['experimental_four_command_removal'],'GIL':False,'DB_connections':0,'handshake_PID':c.backend_pid,'runtime':str(root)}))
