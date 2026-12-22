from pathlib import Path
import sys,json,os,time,shutil
z=Path(__file__).resolve().parent;h=z.parents[1]/'project-notes/measurements'/z.name
def check():
    progress=h/'progress.jsonl'
    last=json.loads(progress.read_text().splitlines()[-1]) if progress.exists() else {}
    path=Path(last['log']) if last.get('log') else None
    print(time.strftime('%F %T %Z'),'archived',len(list((h/'accepted').glob('*.json'))),len(list((h/'other-v2').glob('*.json.gz'))),'supp', len(list((h/'supplement').glob('*/closed-*.json'))),'points',len(list((h/'supplement/closed').glob('*.json'))),'free MiB',shutil.disk_usage(h).free//2**20, 'stage',last.get('name'), last.get('pid',last.get('code')))
    if path and path.is_file():
        with path.open('rb') as f:
            f.seek(max(0,path.stat().st_size-3000))
            print(f.read().decode(errors='replace').splitlines()[-2:])
    for p in sorted(h.glob('chain-*.exit'))[-1:]:print(p.name,p.read_text().strip())
if __name__=='__main__':check()
