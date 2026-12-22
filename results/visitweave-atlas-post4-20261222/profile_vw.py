"""Offline experiment binding. Never starts a server or a database."""
import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT / 'project-notes/measurements/visitweave-full-20261221'
RUNTIME = OLD / 'snapshot'
MODULES = HERE / 'prototype'
VERSION = 'dd5985001e852ffa4cb39d0e43b1916ba4f5be2f'
FLAGS = dict(SHAPE='1m', SIMPLE='1', POST='1', TREAT='unnamed',
             VW_DIAG='both', EXCLUSION='local', JAC_QUERY_CACHE='1',
             JAC_QUERY_CACHE_BY_ORIGIN='0', JAC_DB_POOL='1')
if not __debug__:
    raise RuntimeError('Assertions are required for this prototype')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ref(path):
    return dict(path=str(path), sha256=sha(path))


def verify():
    p = HERE / 'provenance'
    assert sha(p / 'results.sha256') == 'd8433b9b00f85eb37830b77e0fd895c8ed990f24e0c52ff3104676040bed79da'
    files = {name: digest for digest, name in (line.split(None, 1) for line in
             (p / 'results.sha256').read_text().splitlines())}
    assert sha(HERE/'edge21/probe_edge.py')=='3369e12705999d888f18e67e2630466de5a36ce71347aa65886bdd79001b5934'
    files['probe123.py']='56d82c3a66c5bbb8b0484c5c9ba86a22f674eaefa223e98baed8ed259224caaa'
    scripts = ['probe123.py','shape.py','owner_inline.py','enqueue.py','upstream.py','bg_prepared.py']
    for name in scripts:
        assert sha(MODULES/name) == files[name], name
    assert sha(RUNTIME/'jac/jaclang/runtime/ttg_access_plan.py') == files['upstream.py']
    return [ref(MODULES/name) for name in scripts]


def adapt(version, scratch):
    """Use a NEW per-run scratch directory and the stock service-2 boundary."""
    v = copy.deepcopy(version)
    cache = Path(scratch).resolve()
    if cache == OLD or OLD in cache.parents:
        raise ValueError('Do not reuse historical evidence directories')
    for sub in ('tmp','compiler','runtime'):
        (cache/sub).mkdir(parents=True, exist_ok=True)
    env = v['environment']
    env.update(FLAGS, TTG_RUNTIME_SOURCE=str(RUNTIME), TTG_RUNTIME_CACHE=str(cache/'runtime'),
               TTG_CACHE_DIR=str(cache/'compiler'), TMPDIR=str(cache/'tmp'))
    v.update(runtime_source_commit=VERSION, visitweave_commit=VERSION,
             source_freeze=ref(RUNTIME/'files.json'),runtime_worktree='post4 + edge21 1m + owner inline v1, capacity 16384')
    v['python_paths'] = [str(HERE),str(MODULES)] + [p for p in v['python_paths']
                          if p not in (str(HERE),str(MODULES))]
    steps = v['observer_installers']
    if any(x['module']=='runtime_check' for x in steps):
        raise ValueError('Use the original pre-overlay version, not two runtime installers')
    steps.append(dict(module='runtime_check'))
    return v
