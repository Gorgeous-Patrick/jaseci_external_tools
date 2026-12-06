"""Explicit Dec6 ablation; both TTG arms use Always, never Beta admission."""
MODES = ('off', 'base', 'adaptive')
LABELS = {'off': 'Off', 'base': 'TTG Base', 'adaptive': 'TTG Adaptive'}


def mode_settings(mode):
    if mode not in MODES:
        raise ValueError(mode)
    return dict(topology_index=True, prefetch_limit=2048, prefetch_workers=1,
                cross_root_resolve=True, async_prefetch='thread',
                prefetching='none' if mode == 'off' else 'ttg_dependency',
                ttg_fused_sql=mode != 'off', ttg_background_sql=mode != 'off',
                ttg_prefetch_model='always', ttg_sqlregion_prediction=mode == 'adaptive')
