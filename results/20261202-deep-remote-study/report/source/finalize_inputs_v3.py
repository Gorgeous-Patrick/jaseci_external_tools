"""Append the accepted one-case explanation; preserve the 192-cell payload."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]

def ref(path):
    path=Path(path).resolve()
    return dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())

def build():
    e=ROOT/'project-notes/measurements/ttg-deep-report-20261202'
    original=e/'report-inputs-final-v2/report-inputs.json'
    assert ref(original)['sha256']=='556d9dc46dcfcd09083b9f5dbdf67207f45f7f6b145b2dc61ce4f259095dcb12'
    source=ROOT/'project-notes/measurements/ttg-deep-remote-20261202/tpch-slowcase-explanation-v1/summary.json'
    assert ref(source)['sha256']=='a5fb8014a6bddf6dff8ac3d9c48a881048d22055c660f105192b2e3d52c207c7'
    data=json.loads(original.read_text())
    data['tpch_diagnostic']=json.loads(source.read_text())
    review=ROOT/'project-notes/measurements/ttg-deep-remote-review-20261202'
    for label,path in (
        ('TPC_H_Q8_explanation',source),
        ('TPC_H_Q8_manifest',source.with_name('manifest.json')),
        ('TPC_H_Q8_review',review/'tpch-Q8-slowcase-numeric-scope-review-v1.json'),
        ('candidate66_numeric_review',review/'report-candidate-v2-numeric-mapping-v1.json')):
        data['evidence'][label]=ref(path)
    before=json.loads(original.read_text())
    assert all(data[k]==v for k,v in before.items() if k!='evidence')
    out=e/'report-inputs-final-v3';out.mkdir(exist_ok=False)
    p=out/'report-inputs.json';p.write_text(json.dumps(data,indent=2)+'\n')
    m=out/'manifest.json'
    m.write_text(json.dumps(dict(passed=True,source=ref(__file__),prior_input=ref(original),
        final_input=ref(p),explanation=ref(source),numeric_payload_unchanged=True,
        delta='Only additive accepted Q8 explanation/evidence; all original fields except evidence unchanged.'),indent=2)+'\n')
    print(json.dumps(ref(m)))

if __name__=='__main__':build()
