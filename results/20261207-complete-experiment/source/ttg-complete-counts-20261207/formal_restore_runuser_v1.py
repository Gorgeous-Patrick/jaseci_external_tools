"""SOURCE-ONLY bounded restoration of needed NEW-formal archived references.

No import-time work/CLI/cleanup. Never extractall or rewrite original references.
Only exact regular members with the original map's SHA may enter NEW analysis
staging. Caller processes one bounded cell/workflow at a time, seals derivatives,
then coordinates separately authorized scratch reuse; all remote archives stay.
"""
import hashlib
import json
import math
from pathlib import Path
import shlex
import shutil
import subprocess
import tarfile
import threading

from formal_retention import checked
from remote import RemoteOwned, ref, ssh_args


REMOTE_READ = r'''
import json,os,pathlib,sys
r=pathlib.Path(sys.argv[1]);o=sys.argv[2];n=sys.argv[3];h=sys.argv[4]
assert r.parent==pathlib.Path.home()/'.local/share'and r.name=='ttg-cost-model-accuracy-20261203-'+o[:8]
m=json.loads((r/'owner.json').read_text());assert m['owner']==o and m['uid']==os.getuid()
assert pathlib.Path(n).name==n and n.startswith('cell-')and n.endswith('.tar.xz')
p=r/'archives'/n;assert p.is_file()and not p.is_symlink()and not p.parent.is_symlink()
v=json.loads(p.with_name(n+'.verified.json').read_text());assert v['passed']and v['owner']==o and v['sha256']==h
with p.open('rb')as f:
 for b in iter(lambda:f.read(1048576),b''):sys.stdout.buffer.write(b)
'''


def restore_refs(allowlist_ref, requested_refs, staging, *, max_archive_bytes,
                 max_materialized_bytes, max_total_staging_bytes, transfer_timeout_seconds=1800):
    """After stopped formal capture only; strict byte bounds, no native calls."""
    allowlist = json.loads(checked(allowlist_ref).read_text())
    plan = json.loads(checked(allowlist['plan']).read_text())
    remote = RemoteOwned(plan['reservation']['path'])
    owner = remote.reservation['owner']
    staging = Path(staging)
    assert staging.parent == Path('/run/user/1007') and not staging.exists()
    assert staging.name.startswith('ttg-cost-model-accuracy-20261203-' + owner[:8] + '-formal-analysis-')
    assert requested_refs and all(type(n) is int and n > 0 for n in
        (max_archive_bytes, max_materialized_bytes, max_total_staging_bytes))
    assert max_archive_bytes <= 2 * 1024**3
    assert max_archive_bytes + max_materialized_bytes + 1024**2 <= max_total_staging_bytes
    assert type(transfer_timeout_seconds) in (int,float) and math.isfinite(transfer_timeout_seconds)
    assert transfer_timeout_seconds>0
    assert shutil.disk_usage('/run/user/1007').free > max_total_staging_bytes + 2 * 1024**3
    mapping_ref = allowlist['restore_map']
    mapping = json.loads(checked(mapping_ref).read_text())
    assert mapping['owner'] == owner and mapping['original_sample'] == allowlist['sample']
    original_rows = {row['original_path']:row for row in mapping['files']}
    dependency = json.loads(checked(allowlist['shared_dependencies']).read_text())
    shared = {row['path']:row for row in dependency['refs']}
    selected, shared_refs = {}, []
    for original in requested_refs:
        if original['path'] in original_rows:
            row = original_rows[original['path']]
            assert original['sha256'] == row['sha256']
            if 'bytes' in original:
                assert original['bytes'] == row['bytes']
            selected[row['archive_path']] = (dict(original), row)
        else:
            assert original['path'] in shared
            assert original['sha256'] == shared[original['path']]['sha256']
            shared_refs.append(dict(original))
    archive_receipt = json.loads(checked(allowlist['archive_receipt']).read_text())
    unique_sizes={}
    for original,row in selected.values():
        assert unique_sizes.setdefault(original['sha256'],row['bytes'])==row['bytes']
    for item in shared_refs:
        n=checked(item).stat().st_size
        assert unique_sizes.setdefault(item['sha256'],n)==n
    materialized=sum(unique_sizes.values())
    assert materialized <= max_materialized_bytes
    assert archive_receipt['archive_bytes'] <= max_archive_bytes
    staging.mkdir(mode=0o700)
    (staging/'objects').mkdir(mode=0o700)
    (staging/'analysis-owner.json').write_text(json.dumps(dict(owner=owner,
        phase='bounded_formal_analysis',source=ref(__file__),original_refs_unchanged=True))+'\n')
    archive = staging/'verified-cell.tar.xz'
    args=[remote.reservation['remote_root'],owner,Path(archive_receipt['archive']).name,archive_receipt['sha256']]
    error_stream=(staging/'transfer.stderr').open('wb')
    process = subprocess.Popen(ssh_args()+[shlex.join(['python3','-c',REMOTE_READ,*args])],
        stdout=subprocess.PIPE,stderr=error_stream)
    expired=threading.Event()
    def deadline():
        expired.set()
        if process.poll() is None:
            process.terminate()  # This exact owned SSH Popen only, no group signals.
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill()
    timer=threading.Timer(transfer_timeout_seconds,deadline)
    timer.daemon=True;timer.start()
    restored=[]
    try:
        digest,total=hashlib.sha256(),0
        with archive.open('xb') as stream:
            while True:
                block=process.stdout.read(1024**2)
                if expired.is_set():raise TimeoutError('Owned restore transfer overall deadline')
                if not block:break
                total+=len(block);assert total<=max_archive_bytes
                stream.write(block);digest.update(block)
        assert process.wait(timeout=60)==0 and total==archive_receipt['archive_bytes']
        assert not expired.is_set(), 'Restore transfer deadline expired'
        timer.cancel()
        assert digest.hexdigest()==archive_receipt['sha256']
        expected={row['archive_path']:row for row in mapping['files']}
        seen=set();manifest_seen=False
        with tarfile.open(archive,'r|xz') as bundle:
            for member in bundle:
                assert member.isfile()and not Path(member.name).is_absolute()and'..'not in Path(member.name).parts
                content=bundle.extractfile(member);assert content is not None
                if member.name=='RESTORE-MAP.json':
                    assert not manifest_seen
                    assert hashlib.sha256(content.read()).hexdigest()==mapping_ref['sha256']
                    manifest_seen=True;continue
                assert manifest_seen and member.name in expected and member.name not in seen
                row=expected[member.name];assert member.size==row['bytes'];seen.add(member.name)
                if member.name not in selected:continue
                original,_=selected[member.name]
                path=staging/'objects'/row['sha256']
                h,size=hashlib.sha256(),0
                existing=path.exists()
                if existing:
                    assert ref(path)['sha256']==original['sha256'] and path.stat().st_size==row['bytes']
                # Still consume/hash EVERY member stream, including equal-SHA
                # aliases. One physical object; every original mapping retained.
                output=None if existing else path.open('xb')
                try:
                    for block in iter(lambda:content.read(1024**2),b''):
                        size+=len(block);assert size<=row['bytes']
                        if output is not None:output.write(block)
                        h.update(block)
                finally:
                    if output is not None:output.close()
                assert size==row['bytes']and h.hexdigest()==original['sha256']
                restored.append(dict(original_ref=original,restored_ref=ref(path),
                                     archive_member=member.name))
        assert seen==set(expected)and len(restored)==len(selected)
        for original in shared_refs:
            source=checked(original);path=staging/'objects'/original['sha256']
            if not path.exists():shutil.copyfile(source,path)
            assert ref(path)['sha256']==original['sha256']
            restored.append(dict(original_ref=original,restored_ref=ref(path),
                                 shared_original_retained=True))
        assert sum(p.stat().st_size for p in staging.rglob('*') if p.is_file())<=max_total_staging_bytes
        result=dict(passed=True,source=ref(__file__),allowlist=allowlist_ref,
            original_refs_unchanged=True,archive_sha256=archive_receipt['sha256'],
            restored=restored,compressed_bytes=total,materialized_bytes=materialized,
            max_total_staging_bytes=max_total_staging_bytes,
            remote_archives_untouched=True,cleanup_executed=False)
        (staging/'restore-receipt.json').write_text(json.dumps(result,indent=2)+'\n')
        return result
    except BaseException as error:
        (staging/'restore-failure.json').write_text(json.dumps(dict(passed=False,
            allowlist=allowlist_ref,error=type(error).__name__+': '+str(error),
            transfer_timeout_seconds=transfer_timeout_seconds,deadline_expired=expired.is_set(),
            partial_staging_preserved=True,original_refs_unchanged=True))+'\n')
        raise
    finally:
        timer.cancel()
        if process.poll()is None:
            process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
        error_stream.close()
