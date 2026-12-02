"""Package a sealed, derived Access map. Never executes Jac or a workload."""
import argparse
import hashlib
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--input', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
d = json.loads(a.input.read_text())
for r in [d['app_source'], d['source'], d['index'], d['enrichment_source'], *d['traces']]:
    assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest() == r['sha256'], r['path']
d.update(schema='jac.ttg.access-map', version=1,
         source_lines=Path(d['app_source']['path']).read_text().splitlines(),
         derived_input={'path':str(a.input.resolve()), 'sha256':hashlib.sha256(a.input.read_bytes()).hexdigest()})
a.output.parent.mkdir(parents=True, exist_ok=True)
a.output.write_text(json.dumps(d, separators=(',',':')) + '\n')
print('Exported',len(d['occurrences']),'Access occurrences and',len(d['blocks']),'SQL descriptors')
