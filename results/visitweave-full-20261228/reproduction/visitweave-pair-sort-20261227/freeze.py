"""Snapshot with a Query message for single, fully rendered compiler reads only."""
from pathlib import Path
import hashlib,json
D=Path(__file__).resolve().parent
M=D.parents[1]/'project-notes/measurements'
before=M/'visitweave-owner-only-20261227'/'snapshot'
after=M/D.name/'snapshot'
def digest(b):return hashlib.sha256(b).hexdigest()
def edit(s):
 start=s.index('impl PgWireConnection.run_batch')
 a,s=s[:start],s[start:]
 needle="    wire = b''.join(frames) + _frame('S', b'');"
 assert s.count(needle)==1 and s.count("'sync_count': 1")==2
 s=s.replace(needle,needle+"""
    single_q = len(statements) == 1 and not statements[0][1] and getattr(statements[0][0], '_vw_scalar_read', False) is True;
    if single_q {
        wire = _frame('Q', statements[0][0].encode('utf-8') + b'\\x00');
    }""").replace("'sync_count': 1","'sync_count': (0 if single_q else 1), 'simple_query': single_q")
 return a+s
refs=[]
for ref in json.loads((before/'files.json').read_text()):
 p=Path(ref['path']);dest=after/p.relative_to(before)
 data=p.read_bytes();assert digest(data)==ref['sha256']
 if p.name=='pgwire.impl.jac':data=edit(data.decode()).encode()
 dest.parent.mkdir(exist_ok=True,parents=True)
 if dest.exists():assert dest.read_bytes()==data
 else:dest.write_bytes(data)
 refs.append(dict(path=str(dest),sha256=digest(data)))
assert len(refs)==2307
(after/'files.json').write_text(json.dumps(refs,indent=2)+'\n')
