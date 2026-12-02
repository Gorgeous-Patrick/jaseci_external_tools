"""One stopped-window replay in NEW decompressed staging; old accepted evidence stays immutable."""
import argparse,gzip,hashlib,json,shutil,time
from pathlib import Path
from metrics_v2 import summarize
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1];E=ROOT/'project-notes/measurements/ttg-deep-remote-20261202'
def read(p):return json.loads(Path(p).read_text())
def ref(p):p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def checked(r):assert ref(r['path'])==r;return Path(r['path'])
def run(output):
    output=Path(output).resolve();assert output.is_relative_to(E)and not output.exists();output.mkdir(parents=True)
    sweep=read(E/'sweep-v3/index.json');indexes=[]
    for stage in sweep['stages']:
        if stage['stage']!='correctness':continue
        r=stage.get('index')
        if r and read(checked(r))['status']=='complete':indexes.append(r)
    # Include accepted Q5 Off/Conservative for large-record replay, NEVER correctness carry.
    partial=E/'correctness-v3/tpch-Q5-sf001/index.json';indexes.append(ref(partial))
    rows=[]
    for index_ref in indexes:
        index=read(checked(index_ref))
        for row in index['rows']:
            if row['status']!='accepted':continue
            directory=checked(row['summary']).parent;summary=read(row['summary']['path']);expected_path=checked(row['metrics']);expected=read(expected_path)
            target=output/directory.name;assert not target.exists();target.mkdir()
            source_refs=[ref(directory/'lossless-map.json'),row['summary'],row['metrics']]
            mapping={m['original_name']:m for m in read(directory/'lossless-map.json')}
            for p in sorted(directory.iterdir()):
                required=p.name.startswith(('server-','gil-proof-'))and('.jsonl'in p.name)or p.name in('requests.json','requests.json.gz')
                if not p.is_file()or not required:continue
                source_refs.append(ref(p));name=p.name.removesuffix('.gz');destination=target/name
                with(gzip.open(p,'rb')if p.suffix=='.gz'else p.open('rb'))as src,destination.open('xb')as dst:shutil.copyfileobj(src,dst,1024**2)
                if name in mapping:assert ref(destination)['sha256']==mapping[name]['original_sha256']
            started=time.perf_counter();actual=summarize(target,row['variant'],summary['database']);elapsed=time.perf_counter()-started
            assert actual==expected,'Indexed metrics differs from accepted saved metrics: '+directory.name
            for r in source_refs:checked(r)
            (target/'indexed-metrics.json').write_text(json.dumps(actual,indent=2)+'\n')
            rows.append(dict(case=summary['case']['key'],variant=row['variant'],comparison='FULLdict equality',passed=True,index=index_ref,expected_metrics=row['metrics'],indexed_metrics=ref(target/'indexed-metrics.json'),elapsed_seconds=elapsed,source_refs=source_refs,carry_eligible=summary['case']['key']!='tpch-Q5-sf001'))
            print(json.dumps(dict(replayed=len(rows),case=summary['case']['key'],variant=row['variant'],seconds=elapsed)),flush=True)
    result=dict(passed=True,replayed=len(rows),carry_eligible=sum(r['carry_eligible']for r in rows),Q5_partial_NEVER_carried=True,source=ref(OWN/'metrics_v2.py'),rows=rows)
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(passed=True,summary=ref(output/'summary.json'),replayed=len(rows))),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();run(a.output)
