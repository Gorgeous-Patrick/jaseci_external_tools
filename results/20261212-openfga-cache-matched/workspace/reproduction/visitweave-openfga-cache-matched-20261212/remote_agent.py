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
assert ROOT.parent == BASE and ROOT.name == 'visitweave-openfga-cache-matched-20261212-' + OWNER[:8]
assert PORT in (55436, 55437, 55438) and PORT != 5432
DATA = ROOT / 'data'
BIN = Path.home() / '.cache/jac/pg/dist/linux-amd64-18.6.0/bin'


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


def start():
    before = state()
    assert before['pg_status'] == 3 and not before['pidfile_exists']
    result = ctl('-l', str(ROOT / 'startup.log'), '-w', '-t', '60', 'start')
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
        file.write("\n# New VisitWeave Reformulator comparison only\nlisten_addresses='127.0.0.1'\n"
                   f"port={PORT}\nunix_socket_directories='{ROOT / 'socket'}'\n"
                   "shared_buffers='64MB'\nmax_connections=30\nmin_wal_size='32MB'\n"
                   "max_wal_size='64MB'\nlog_statement='none'\nlogging_collector=off\n"
                   "password_encryption='scram-sha-256'\n")
    public = dict(owner=OWNER, study='visitweave-openfga-cache-matched-20261212',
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
    if ACTION == 'credentials':
        # Controller writes this pipe output directly to a private0600 file.
        print((ROOT / 'auth-secret.json').read_text())
    elif ACTION == 'status':
        print(json.dumps(dict(passed=True, action=ACTION, owner=OWNER, root=str(ROOT), port=PORT, **state())))
    elif ACTION in ('start', 'stop'):
        transition = start() if ACTION == 'start' else stop()
        print(json.dumps(dict(passed=True, action=ACTION, owner=OWNER, **transition)))
    else:
        raise ValueError('Unsupported owned action')
