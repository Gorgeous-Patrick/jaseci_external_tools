"""Count-only workload registry; source preparation only, no DB or policy choice.

This file deliberately reuses the accepted Dec 7 adapters. OpenMRS is routed
directly to its unchanged original adapter because the complete-experiment
adapter has no OpenMRS preparation branch. Operation IDs are generated from
the returned ordered operations so no per-app operation count is invented.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EXEC = ROOT / 'reproduction/ttg-cost-model-accuracy-20261203/execution'
EXTERNAL = ROOT / 'jaseci_external_tools'
for entry in (str(ROOT), str(EXEC), str(EXTERNAL)):
    if entry not in sys.path:
        sys.path.insert(0, entry)


def _load_exact(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f'Cannot bind exact source module {path}')
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_ADAPTER_PATH = EXEC / 'adapters.py'
_existing_adapters = sys.modules.get('adapters')
if (_existing_adapters is not None
        and Path(_existing_adapters.__file__).resolve() != _ADAPTER_PATH.resolve()):
    raise ImportError('Ambiguous adapters module already loaded from another source')
if _existing_adapters is None:
    _existing_adapters = _load_exact('adapters', _ADAPTER_PATH)
sys.modules['adapters'] = _existing_adapters
Prepared = _existing_adapters.Prepared

_COMPLETE_SUITE_PATH = ROOT / 'reproduction/ttg-complete-experiment-20261207/suite_adapters.py'
_complete_suite = _load_exact('ttg_dec7_complete_suite_adapters', _COMPLETE_SUITE_PATH)
COMPLETE_CASES = _complete_suite.CASES
prepare_complete = _complete_suite.prepare

DEEP_CASES = tuple(
    f'deep/{name}/larger' for name in (
        'watershed_reaches', 'assembly_bom', 'escalation_org', 'curriculum_modules',
        'clinical_rounds', 'supply_provenance', 'network_faults', 'legal_evidence',
        'energy_distribution', 'incident_causality'))
COUNT_CASES = (
    *DEEP_CASES,
    'jdrive255',
    'daytrader/holdings100',
    'openmrs-concept-set/larger',
    'keycloak-attribute-inheritance/larger',
    'conditional-business/keycloak_composite_roles/larger',
    'conditional-business/ofbiz_manufacturing_bom/larger',
    'conditional-business/odoo_phantom_bom/larger',
)
COUNT_MODES = ('off', 'base')
assert len(COUNT_CASES) == 17 and len(set(COUNT_CASES)) == 17
assert set(COUNT_CASES) == set(COMPLETE_CASES)


def _prepare_openmrs(directory: Path, seed: int) -> Prepared:
    from conditional_business_suite.openmrs_concept_set.prepare import adapter

    app = 'openmrs_concept_set'
    scale = 'larger'
    bound = adapter(app, scale, seed)
    raw = bound.prepare_case(app, scale, seed, directory)
    source_dir = Path(raw['source_dir']).resolve()
    metadata = dict(raw['fixture_metadata'], family=app,
                    classification='core_suitable')

    def setup(client):
        context = bound.setup(client)
        if isinstance(context, dict):
            context.pop('token', None)
        return context

    return Prepared(
        dict(case_id='openmrs-concept-set/larger', family=app, scale=scale,
             classification='core_suitable'),
        source_dir, raw['environment'], metadata, raw['operations'], setup,
        bound.verify,
        lambda client, op, envelope, context:
            bound.compare(client, op, envelope, context))


def prepare(case_id: str, directory: str | Path, seed: int = 42) -> Prepared:
    if case_id not in COUNT_CASES:
        raise ValueError('Case is not in the frozen 17-workload count registry')
    if seed != 42:
        raise ValueError('Count-only fixture seed is fixed at 42')
    directory = Path(directory).resolve()
    if case_id == 'openmrs-concept-set/larger':
        return _prepare_openmrs(directory, seed)
    return prepare_complete(case_id, directory, seed=seed)


def _fixture_sha256(prepared: Prepared) -> str:
    metadata = prepared.fixture_metadata
    for key in ('fixture', 'fixture_ref'):
        value = metadata.get(key)
        if isinstance(value, dict) and isinstance(value.get('sha256'), str):
            return value['sha256']
    value = metadata.get('fixture_sha256')
    if isinstance(value, str) and value:
        return value
    candidates = (prepared.source_dir / 'dataset/fixture.json',
                  prepared.source_dir / 'fixture.json')
    found = [p for p in candidates if p.is_file() and not p.is_symlink()]
    if len(found) != 1:
        raise ValueError('Prepared workload lacks one exact fixture SHA reference')
    return hashlib.sha256(found[0].read_bytes()).hexdigest()


def source_ref(path: str | Path) -> dict:
    path = Path(path).resolve(strict=True)
    if path.is_symlink() or not path.is_file():
        raise ValueError('Business source binding must be a regular file')
    return dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def _operation_payload(prepared: Prepared) -> list[dict]:
    result = []
    for ordinal, operation in enumerate(prepared.operations):
        result.append({
            # Stable capture identity; the adapter's actual operation remains
            # unmodified and in its original order.
            'operation_id': f'{prepared.case["case_id"]}::op-{ordinal:02d}',
            'source_op_id': operation.get('op_id'),
            'ordinal': ordinal,
            'walker': operation['walker'],
            'body': operation.get('body', {}),
            'target_key': operation.get('target_key'),
        })
    if not result:
        raise ValueError('Prepared workload has no declared business operations')
    return result


def _business_roots(prepared: Prepared) -> list[str]:
    root = prepared.source_dir.resolve()
    candidates = [root / 'app', root]
    for candidate in candidates:
        if candidate.is_dir() and any(
                p.is_file() and not p.is_symlink() and p.suffix == '.jac'
                for p in candidate.iterdir()):
            return [str(candidate.resolve())]
    raise ValueError('Prepared app has no direct business .jac root')


def _business_source_refs(prepared: Prepared) -> list[dict]:
    refs = []
    for root in _business_roots(prepared):
        for path in sorted(Path(root).rglob('*.jac')):
            if path.is_file() and not path.is_symlink():
                refs.append(dict(path=str(path.resolve()),
                                 sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    if not refs:
        raise ValueError('No business Jac bytes covered by the explicit source root')
    return refs


def workflow_metadata(prepared: Prepared, *, policy_mode: str,
                      repeat_id: str, process_id: int, workflow_id: str,
                      source_reuse_receipt_ref: dict) -> dict:
    """Build the T13 identity from the exact prepared inputs, without imports."""
    if policy_mode not in COUNT_MODES:
        raise ValueError('Count-only modes are Off and Base')
    if type(process_id) is not int or process_id <= 0:
        raise ValueError('process_id must be the positive native server PID')
    if (type(source_reuse_receipt_ref) is not dict
            or not isinstance(source_reuse_receipt_ref.get('path'), str)
            or not isinstance(source_reuse_receipt_ref.get('sha256'), str)
            or len(source_reuse_receipt_ref['sha256']) != 64):
        raise ValueError('Exact source-reuse receipt path and SHA256 are required')
    ordered = _operation_payload(prepared)
    fixture_sha = _fixture_sha256(prepared)
    fp_data = dict(case_id=prepared.case['case_id'], fixture_sha256=fixture_sha,
                   operations=ordered)
    input_fingerprint = hashlib.sha256(
        json.dumps(fp_data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    roots = _business_roots(prepared)
    return dict(
        case_id=prepared.case['case_id'],
        app=prepared.case.get('app', prepared.case.get('family')),
        scale=prepared.case.get('scale'),
        repeat_id=repeat_id,
        process_id=process_id,
        source_reuse_receipt_ref=dict(source_reuse_receipt_ref),
        workflow_id=workflow_id,
        policy_mode=policy_mode,
        fixture_sha256=fixture_sha,
        input_fingerprint=input_fingerprint,
        business_source_roots=roots,
        business_source_refs=_business_source_refs(prepared),
        expected_operation_ids=[item['operation_id'] for item in ordered],
        ordered_operations=ordered,
    )


def identity_for_operation(workflow: dict, operation_id: str) -> dict:
    if operation_id not in workflow['expected_operation_ids']:
        raise ValueError('Operation is outside the prepared workflow')
    return {key: workflow[key] for key in (
        'case_id', 'app', 'scale', 'repeat_id', 'process_id', 'workflow_id',
        'policy_mode', 'fixture_sha256', 'input_fingerprint', 'business_source_roots')} | {
            'operation_id': operation_id}


def next_http_request_id(client) -> str:
    """Exact request ID format from the byte-bound existing client."""
    if type(client.generation) is not int or type(client.requests) is not list:
        raise TypeError('Expected the accepted performance client identity fields')
    return f'{client.generation}:{len(client.requests)}'


def write_dispatch_identity(sample_dir: str | Path, *, workflow: dict,
                            operation_id: str, http_request_id: str) -> dict:
    """Atomically publish only public identity metadata for the next request."""
    sample = Path(sample_dir).resolve()
    if sample.is_symlink() or not sample.is_dir():
        raise ValueError('Count identity sample root must be a real directory')
    server_generation = http_request_id.split(':', 1)[0]
    if not server_generation.isdigit():
        raise ValueError('HTTP request ID lacks the accepted generation prefix')
    name = f'count-current-identity-g{server_generation}.json'
    target = sample / name
    temp = sample / (name + '.new')
    if target.is_symlink() or temp.exists() or temp.is_symlink():
        raise ValueError('Count identity path is symlinked or has an unresolved temp')
    row = dict(http_request_id=http_request_id,
               server_generation=server_generation,
               identity=identity_for_operation(workflow, operation_id))
    with temp.open('x') as stream:
        json.dump(row, stream, sort_keys=True, separators=(',', ':'))
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, target)
    return dict(path=str(target),
                sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                http_request_id=http_request_id, operation_id=operation_id)


def schedule() -> list[dict]:
    """One full workflow per mode per case; no repeats or performance claim."""
    return [dict(case_id=case_id, policy_mode=mode, repeat_id='count-only-0',
                 expected_workflows=1)
            for case_id in COUNT_CASES for mode in COUNT_MODES]
