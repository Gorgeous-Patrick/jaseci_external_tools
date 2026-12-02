"""Freeze the delivered renderer/input/output inventory without changing them."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[2]
OWN=Path(__file__).resolve().parent
E=ROOT/'project-notes/measurements/ttg-deep-report-20261202'

def ref(path):
    path=Path(path).resolve()
    return dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())

def seal():
    out=E/'report-final-v1'
    manifest=json.loads((out/'manifest.json').read_text())
    assert manifest['pages']==67 and manifest['passed']
    checks=json.loads((out/'layout-checks.json').read_text())
    assert len(checks)==67 and all(x['passed'] and x['footer_exclusion_passed'] for x in checks)
    prior=E/'report-candidate-v2'
    changed=[i for i in range(1,67) if ref(prior/f'slide-{i:02}.png')['sha256']!=ref(out/f'slide-{i:02}.png')['sha256']]
    assert changed==[12,15,16,17,18,19,20,63,64],changed
    previous=json.loads((E/'report-inputs-final-v2/report-inputs.json').read_text())
    final=json.loads((E/'report-inputs-final-v3/report-inputs.json').read_text())
    assert all(final[k]==v for k,v in previous.items() if k!='evidence')
    source_dir=out/'source';source_dir.mkdir(exist_ok=False)
    sources=[]
    for name in ('render_report_final_v1.py','deck.py','finalize_inputs_v3.py','seal_final_v1.py'):
        src=OWN/name;dest=source_dir/name;shutil.copyfile(src,dest)
        assert ref(src)['sha256']==ref(dest)['sha256']
        sources.append(dict(original=ref(src),frozen=ref(dest)))
    artifacts=[ref(out/'manifest.json')]+manifest['artifacts']
    for item in artifacts:
        assert ref(item['path'])['sha256']==item['sha256']
    result=dict(passed=True,pdf=manifest['pdf'],pages=67,render_manifest=ref(out/'manifest.json'),
        sources=sources,inputs=ref(E/'report-inputs-final-v3/report-inputs.json'),
        input_manifest=ref(E/'report-inputs-final-v3/manifest.json'),artifacts=artifacts,
        prior_candidate=ref(prior/'manifest.json'),prior66_changed_PNG_pages=changed,
        unchanged_prior_PNG_pages=57,added_page=67,prior_numeric_fields_unchanged=True,
        main_visual=ref(E/'root-final-visual-review-v1.json'),
        scope='Frozen final output/source inventory; no further edits or render.')
    path=out/'frozen-inventory-v1.json';path.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(ref(path)))

if __name__=='__main__':seal()
