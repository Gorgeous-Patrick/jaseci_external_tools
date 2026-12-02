"""Local frozen PgWire admin over the study SSH tunnel; private credentials never logged."""
import json,sys
from pathlib import Path
import jaclang
from jaclang.data.pgwire import PgWireConnection
E=Path(__file__).resolve().parents[2]/'project-notes/measurements/ttg-deep-remote-20261202'
route=json.loads((E/'connection-v1.json').read_text())
secret=json.loads((E/'pg-secret.json').read_text())
for line in sys.stdin:
    conn=None
    try:
        request=json.loads(line)
        conn=PgWireConnection(user=secret['user'],password=secret['password'],host=route['local_host'],
            port=route['local_port'],database=request.get('database','postgres'),application_name='ttg-deep-owned-admin',timeout=60)
        rows=conn.run(request['sql'],**request.get('params',{}))
        result=dict(ok=True,rows=rows,backend_pid=conn.backend_pid)
    except Exception as error:
        message=str(error).replace(secret['password'],'<redacted>')
        result=dict(ok=False,error=type(error).__name__+': '+message)
    finally:
        if conn is not None:conn.close()
    print('TTG_ADMIN_RESULT='+json.dumps(result),flush=True)
