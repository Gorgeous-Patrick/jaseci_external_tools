"""Local functional checks only. No production URLs, old results or remote DBs."""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile

from prepare import HERE, REPRO, SUITE, WORKSPACE, prepare

JAC = REPRO / "ttg-littlex-freethreaded/python.sh"
JS = REPRO / "visitweave-reformulator-20261211/js/node_modules"
DEFAULT_BIN = Path.home() / ".cache/jac/pg/dist/linux-amd64-18.6.0/bin"


def smoke(app, scale, out, pg, configure=None, audit=None):
    prepare(app, scale, out, configure)
    cache = Path(os.environ.get("VW_SMOKE_CACHE", out.parent / "cache")).resolve()
    cache.mkdir(exist_ok=True)
    env = dict(os.environ, PYTHONPATH=str(WORKSPACE / "jac-ttg/jac"), NODE_PATH=str(JS),
               XDG_CACHE_HOME=str(cache), JAC_CACHE_HOME=str(cache), PYTHONDONTWRITEBYTECODE="1")
    for var in ("DATABASE_URL", "JAC_DB_URL", "PYTHONOPTIMIZE"):
        env.pop(var, None)

    def run(args, cwd, name, timeout=120):
        with (out / (name + ".log")).open('x') as stream:
            subprocess.run(args, cwd=cwd, env=env, timeout=timeout, check=True,
                           stdout=stream, stderr=subprocess.STDOUT)

    print(out, flush=True)
    jac = [JAC, "-B", HERE / "run_jac.py"]
    if audit:
        assert pg is None and audit in ('CT', 'T3')
        archived = SUITE / 'results/20261219-workload-fidelity-audit/evidence' / audit
        for name in ('server.jac', 'native_suite.py', 'expected.json'):
            shutil.copyfile(archived / name, out / 'jac' / name)
        jac.append('--audit')
    if pg is None:
        run(jac, out / 'jac', 'memory')
        return
    with tempfile.TemporaryDirectory(prefix="vw-pg-") as tmp:
        tmp = Path(tmp)
        secret = secrets.token_hex(20)
        cluster = tmp / 'pg'
        (tmp / 'pw').write_text(secret + '\n')
        run([pg / 'initdb', '--no-sync', '-D', cluster, '--auth-host=scram-sha-256',
             '--auth-local=trust', '--pwfile', tmp / 'pw', '-U', 'vwsmoke',
             '-E', 'UTF8', '--no-locale'], tmp, 'init')
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        ctl = [pg / 'pg_ctl', '-D', cluster, '-w']
        try:
            run([*ctl, '-l', out / 'postgres.log', '-o',
                 f'-h 127.0.0.1 -p {port} -k {tmp} -c shared_buffers=16MB -c max_connections=20 -c jit=off',
                 'start'], tmp, 'start')
            url = f'postgresql://vwsmoke:{secret}@127.0.0.1:{port}/postgres'
            env.update(JAC_DB_URL=url, DATABASE_URL=url)
            run(jac, out / 'jac', 'walkers')
            run(['node', HERE / 'run_js.js'], out / 'js', 'sequelize')
            run([*jac, '--verify'], out / 'jac', 'verify')
        finally:
            if (cluster / 'postmaster.pid').exists():
                run([*ctl, '-m', 'fast', 'stop'], tmp, 'stop')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--memory', action='store_true')
    parser.add_argument('--edge-cases', action='store_true')
    parser.add_argument('--pg-bin', type=Path, default=DEFAULT_BIN)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(exist_ok=False, parents=True)
    for app, scale in [('contao_navigation', 'departments' if args.memory else 'moderate'),
                       ('typo3_menu', 'moderate' if args.memory else 'small'),
                       ('erpnext_cost_rollup', 'larger' if args.memory else 'small')]:
        smoke(app, scale, root / app, None if args.memory else args.pg_bin)
    if args.memory:
        for app, scale, audit in [('contao_navigation', 'departments', 'CT'),
                                  ('typo3_menu', 'moderate', 'T3')]:
            smoke(app, scale, root / (app + '_audit'), None, audit=audit)
    if args.edge_cases:
        from test_fidelity import contao_edges, typo_edges
        for app, scale, configure in [('contao_navigation', 'moderate', contao_edges),
                                      ('typo3_menu', 'small', typo_edges)]:
            smoke(app, scale, root / (app + '_extra'), None if args.memory else args.pg_bin, configure)
    print("OK")
