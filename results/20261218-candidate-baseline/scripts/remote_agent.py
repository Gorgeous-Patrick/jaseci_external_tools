"""Pure-Python lifecycle for ONE new accuracy-study PG; no Jac deployment."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
from uuid import UUID


ACTION, OWNER, ROOT_ARG, PORT_ARG = sys.argv[1:5]
assert str(UUID(OWNER)) == OWNER
BASE = Path.home() / '.local/share'
ROOT = Path(ROOT_ARG)
PORT = int(PORT_ARG)
assert ROOT.parent == BASE and ROOT.name == 'visitweave-candidate-perf-20261218-' + OWNER[:8]
assert PORT in (55436, 55437, 55438) and PORT != 5432
DATA = ROOT / 'data'
BIN = Path.home() / '.cache/jac/pg/dist/linux-amd64-18.6.0/bin'
STUDY = 'visitweave-candidate-perf-20261218'


def study_capacity(enforce=True):
    pg_bytes = archive_bytes = owners = 0
    for candidate in BASE.glob(STUDY + '-*'):
        assert candidate.is_dir() and not candidate.is_symlink()
        record = json.loads((candidate / 'owner.json').read_text())
        assert record['study'] == STUDY and record['root'] == str(candidate) and record['uid'] == os.getuid()
        assert str(UUID(record['owner'])) == record['owner'] and candidate.name == STUDY + '-' + record['owner'][:8]
        for sub, target in (('data', 'pg'), ('archives', 'archives')):
            for directory, dirs, files in os.walk(candidate / sub, followlinks=False):
                for name in dirs + files:
                    assert not (Path(directory) / name).is_symlink()
                size = sum((Path(directory) / name).stat().st_size for name in files)
                if target == 'pg':
                    pg_bytes += size
                else:
                    archive_bytes += size
        owners += 1
    free = shutil.disk_usage(Path.home()).free
    if enforce:
        assert pg_bytes <= 1024**3, 'New study cumulative PG cap'
        assert archive_bytes == 0, 'New study cumulative archive cap'
        assert free >= 10*1024**3, 'Remote free-space floor'
    return dict(PG_bytes=pg_bytes, archive_bytes=archive_bytes, owned_roots=owners, free_bytes=free)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def private_json(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as file:
        json.dump(value, file); file.write('\n')


def ctl(*args):
    return subprocess.run([str(BIN / 'pg_ctl'), '-D', str(DATA), *args],
                          capture_output=True, text=True, timeout=90)


def checked():
    assert not ROOT.is_symlink() and not DATA.is_symlink()
    owner = json.loads((ROOT / 'owner.json').read_text())
    assert (owner['owner'], owner['root'], owner['uid'], owner['port']) == (OWNER, str(ROOT), os.getuid(), PORT)
    assert owner['config_sha256'] == sha(DATA / 'postgresql.conf')
    assert owner['hba_sha256'] == sha(DATA / 'pg_hba.conf')
    return owner


def state():
    result = ctl('status')
    pidfile = DATA / 'postmaster.pid'
    return dict(pg_status=result.returncode, pidfile_exists=pidfile.exists(),
                pid=int(pidfile.read_text().splitlines()[0]) if pidfile.exists() else None,
                free_bytes=shutil.disk_usage(ROOT).free)


def record(action, value):
    with (ROOT / 'lifecycle.jsonl').open('a') as file:
        file.write(json.dumps(dict(action=action, owner=OWNER,
            utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), **value)) + '\n')


CELL=sys.argv[5] if len(sys.argv)>5 else 'control'
INSTRUMENT=len(sys.argv)>6 and sys.argv[6]=='dbtime'
assert CELL.replace('-', '').replace('_','').isalnum()
def start():
    study_capacity()
    before = state()
    assert before['pg_status'] == 3 and not before['pidfile_exists']
    result = ctl('-o', '-c log_min_duration_statement='+('-1' if not INSTRUMENT else '0'), '-l', str(ROOT / (CELL+'.log')), '-w', '-t', '60', 'start')
    assert result.returncode == 0, 'Owned PG startup failed; retained startup log'
    after = state()
    assert after['pg_status'] == 0 and after['pidfile_exists']
    record('start', dict(before=before, after=after))
    return dict(before=before, after=after)


def stop():
    before = state()
    assert before['pg_status'] in (0, 3)
    if before['pg_status'] == 0:
        result = ctl('-m', 'fast', '-w', '-t', '60', 'stop')
        assert result.returncode == 0, 'Owned PG stop failed; no broad signals'
    after = state()
    assert after['pg_status'] == 3 and not after['pidfile_exists']
    record('stop', dict(before=before, after=after))
    return dict(before=before, after=after)


if ACTION == 'init':
    assert not ROOT.exists(), 'Never reuse an old or unowned namespace'
    assert all((BIN / name).is_file() for name in ('initdb', 'postgres', 'pg_ctl'))
    assert shutil.disk_usage(Path.home()).free >= 10 * 1024**3
    study_capacity()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', PORT))  # Repeat the preflight check immediately.
    ROOT.mkdir(parents=True, mode=0o700)
    (ROOT / 'socket').mkdir(mode=0o700)
    (ROOT / 'archives').mkdir(mode=0o700)
    secret = dict(user='ttgaccuracy', password=secrets.token_hex(32))
    private_json(ROOT / 'auth-secret.json', secret)
    fd = os.open(ROOT / 'init-password', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as file:
        file.write(secret['password'] + '\n')
    with (ROOT / 'init.log').open('x') as log:
        result = subprocess.run([str(BIN / 'initdb'), '-D', str(DATA), '-U', secret['user'],
            '--pwfile=' + str(ROOT / 'init-password'), '--auth-local=trust',
            '--auth-host=scram-sha-256', '--no-locale', '--encoding=UTF8'],
            stdout=log, stderr=subprocess.STDOUT, timeout=90)
    assert result.returncode == 0, 'Owned initdb failed; evidence retained'
    with (DATA / 'postgresql.conf').open('a') as file:
        file.write("\n# New VisitWeave Reformulator comparison only\nlisten_addresses='127.0.0.1,141.212.48.139'\n"
                   f"port={PORT}\nunix_socket_directories='{ROOT / 'socket'}'\n"
                   "shared_buffers='64MB'\nmax_connections=30\nmin_wal_size='32MB'\n"
                   "max_wal_size='64MB'\nlog_statement='none'\nlog_parameter_max_length=0\nlog_parameter_max_length_on_error=0\nlog_line_prefix='VW|%m|%p|%d| '\nlogging_collector=off\n"
                   "password_encryption='scram-sha-256'\n")
    with (DATA / 'pg_hba.conf').open('a') as file:
        file.write('\n# Only clarity3 may connect to this dedicated diagnostic instance\nhost all ttgaccuracy 141.212.48.138/32 scram-sha-256\n')
    public = dict(owner=OWNER, study='visitweave-candidate-perf-20261218',
                  root=str(ROOT), uid=os.getuid(), port=PORT, bindir=str(BIN),
                  config_sha256=sha(DATA / 'postgresql.conf'), hba_sha256=sha(DATA / 'pg_hba.conf'),
                  created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    with (ROOT / 'owner.json').open('x') as file:
        json.dump(public, file, indent=2); file.write('\n')
    checked(); record('initialized', dict(config_sha256=public['config_sha256']))
    # Setup readiness only, followed by an owned stop. No native app/sample.
    try:
        started = start()
    finally:
        stopped = stop()
    print(json.dumps(dict(passed=True, action=ACTION, owner=OWNER, root=str(ROOT),
                         port=PORT, config_sha256=public['config_sha256'],
                         hba_sha256=public['hba_sha256'], started=started, stopped=stopped,
                         no_app_or_measurement=True, **state())))
else:
    checked()
    if ACTION == 'readlog':
        import gzip,base64
        assert state()['pg_status']==3
        data=(ROOT/(CELL+'.log')).read_bytes()
        print(json.dumps(dict(sha=hashlib.sha256(data).hexdigest(),content=base64.b64encode(gzip.compress(data,1)).decode())))
    elif ACTION == 'credentials':
        # Controller writes this pipe output directly to a private0600 file.
        print((ROOT / 'auth-secret.json').read_text())
    elif ACTION == 'status':
        print(json.dumps(dict(passed=True, action=ACTION, owner=OWNER, root=str(ROOT), port=PORT, **state())))
    elif ACTION == 'capacity':
        print(json.dumps(dict(passed=True, action=ACTION, owner=OWNER, **study_capacity())))
    elif ACTION in ('start', 'stop'):
        transition = start() if ACTION == 'start' else stop()
        print(json.dumps(dict(passed=True, action=ACTION, owner=OWNER, **transition)))
    else:
        raise ValueError('Unsupported owned action')
