"""Explicit per-port oracle dispatch, outside the measured HTTP interval."""
from pathlib import Path
import jac_side
HERE=Path(__file__).resolve().parents[1]/'visitweave-reformulator-suite-20261211'

def bridge(case):
    parts=case.split('/')
    path=HERE/'ports/deep/bridge.py' if parts[0]=='deep' else HERE/'ports'/parts[0]/'bridge.py'
    return jac_side._module('_external_bridge_'+parts[-2],path)

def request_body(case,operation,context):
    return bridge(case).request_body(operation,context)

def compare(case,envelope,operation,context):
    module=bridge(case)
    if case.startswith('deep/'):
        return module.compare(case.split('/')[1],envelope,operation,context)
    return module.compare(envelope,operation,context)
