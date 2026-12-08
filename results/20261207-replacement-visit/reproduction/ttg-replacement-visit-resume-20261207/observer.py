"""Small actual catalog/background counters; no decision override or native wait.

Projection runs at the existing native close boundary. Its small serialization
cost is included in HTTP. Wire/job events retain actual ID/payload batches.
"""


def install():
    import compact_observer
    original = compact_observer.project_state

    def project(state, capture=None):
        result = original(state, capture)
        background = state.fusion.get('background_sql')
        if isinstance(background, dict):
            result['fusion']['background_sql'] = {
                key: value for key, value in background.items()
                if value is None or type(value) in (bool, int, float, str)
            }
            registry = background.get('sql_blocks')
            if isinstance(registry, dict):
                result['fusion']['background_sql']['sql_blocks'] = dict(registry)
            result['fusion']['background_sql']['sql_regions'] = background.get('sql_regions', [])
            result['fusion']['background_sql']['recursive_calls'] = background.get('recursive_calls', [])
        catalogs = []
        if capture is not None:
            for graph, _ in capture.graphs.values():
                catalog = graph.access_plan.get('sql_blocks', {})
                catalogs.append(dict(walker=str(graph.walker_name), regions=graph.access_plan.get('sql_regions', {}), blocks=[
                    dict(block_id=key, kind=value['kind'], ability=value.get('ability'),
                         member_ids=value['member_ids'], program_keys=value['program_keys'],
                         certificate_key=value.get('certificate_key'))
                    for key, value in catalog.items()
                ]))
        result['effect_sql_block_catalogs'] = catalogs
        return result

    compact_observer.project_state = project
