"""Check the protocol component belongs to the measured HTTP windows."""
import gzip,json
from compare import H,read
from pathlib import Path
n=0;ns=0
for f in sorted((H/'wires').glob('*.json.gz')):
    cap=read(H/'accepted'/f.name.replace('.gz',''))
    p=Path(cap['index']['path']).parent
    http,=p.rglob('http-raw.jsonl')
    by={q['request']:q for q in map(json.loads,http.open())}
    data=json.load(gzip.open(f))['intervals']
    for w in cap['workflows'][3:]:
        for op in w['operations']:
            q=by[op['rid']]
            assert abs((q['end_ns']-q['start_ns'])/1e6-op['http_ms'])<0.0001
            for a,b in data[op['rid']]:
                ns+=1
                assert q['start_ns']<=a<=b<=q['end_ns']
            n+=1
print(n,'evaluation requests',ns,'exchanges all inside HTTP')
