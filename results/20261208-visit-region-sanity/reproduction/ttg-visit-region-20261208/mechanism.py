"""Capability-conditioned TTG evidence; absence of speculative work is data.

The compiler catalog certifies *possible* SQLBlock/SQLRegion mechanisms. It does
not promise that a cell will submit a job or produce a trace. This module keeps
those stages separate and never promotes an unsupported workload based on
runtime counters.
"""

def _recursive_region(value):
    if isinstance(value, str):
        return value == 'recursive_calls' or 'recursive_calls' in value
    if isinstance(value, (tuple, list, set)):
        return any(_recursive_region(item) for item in value)
    if isinstance(value, dict):
        return any(_recursive_region(item) for item in value.values())
    return False


def _contains(value, target):
    if value == target:
        return True
    if isinstance(value, dict):
        return any(_contains(item, target) for item in value.values())
    if isinstance(value, (tuple, list, set)):
        return any(_contains(item, target) for item in value)
    return False


def certified_recursive_capabilities(catalog, business_walkers):
    """Return only certificates emitted for the actual compiled business walkers."""
    rows = {row['walker']: row for row in catalog.get('walkers', [])}
    result = {}
    for walker in sorted(set(business_walkers)):
        row = rows.get(walker)
        calls = row.get('recursive_calls', {}) if row else {}
        regions = row.get('regions', {}) if row else {}
        certified = {}
        for helper, descriptor in calls.items():
            if descriptor.get('traversal') == 'recursive_calls' and descriptor.get('region_id'):
                region = regions.get(descriptor['region_id'], {})
                if region.get('kind') == 'recursive_calls':
                    certified[helper] = dict(
                        region_id=descriptor['region_id'],
                        certificate_key=descriptor.get('source_digest'),
                        helper_name=descriptor.get('helper_name', helper),
                        traversal=descriptor['traversal'])
        result[walker] = dict(
            catalog_present=row is not None,
            certified_helpers=certified,
            supported=bool(certified),
            support_status=('certified' if certified else
                            'no_certified_recursive_region'))
    return result


def recursive_activity(evidence, capabilities):
    """Summarize observed traces/jobs without requiring nonzero activation."""
    trace_count = 0
    for scope in evidence.get('scopes', []):
        trace_count += len(scope.get('call_traces', []) or [])

    recursive_jobs = []
    for event in evidence.get('job_events', []):
        native = event.get('native_event', event)
        region = native.get('region', ()) if isinstance(native, dict) else ()
        if _recursive_region(region):
            recursive_jobs.append(event)

    certified_region_ids = {descriptor['region_id'] for row in capabilities.values()
                            for descriptor in row['certified_helpers'].values()}
    matching_jobs = []
    for event in recursive_jobs:
        native = event.get('native_event', event)
        region = native.get('region', ()) if isinstance(native, dict) else ()
        if any(_contains(region, region_id) for region_id in certified_region_ids):
            matching_jobs.append(event)
    any_certified = any(row['supported'] for row in capabilities.values())
    if matching_jobs:
        status = 'certified_worker_observed'
    elif trace_count and any_certified:
        status = 'certified_scope_trace_observed'
    elif recursive_jobs or trace_count:
        status = 'activity_observed_without_matching_certificate'
    elif any_certified:
        status = 'certified_but_zero_activation'
    else:
        status = 'no_certified_region_zero_activation_valid'
    return dict(
        capabilities=capabilities,
        trace_count=trace_count,
        recursive_worker_submissions=len(recursive_jobs),
        recursive_jobs=recursive_jobs,
        matching_certified_worker_submissions=len(matching_jobs),
        status=status,
        trace_attribution='scope level; native trace payload omits helper identity',
        zero_activation_is_valid=True,
        no_support_inferred_from_job_absence=True)
