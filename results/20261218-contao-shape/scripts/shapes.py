"""Data-only intervention. Reuse the original Contao source and reference."""
from conditional_candidate_ports.contao_navigation import prepare as c

scales = ['small', 'moderate', 'larger', 'open', 'departments']

def adapter(app, scale, seed):
    assert scale in scales
    base = c.adapter(app,'larger' if scale in scales[3:] else scale,seed)
    if scale in scales[3:]:
        # Same role tags and same published/hidden attributes on both trees.
        # At levels 1 and 2, one public channel and four tagged channels.
        for item in base.fixture['nodes']:
            page=item['fields']
            level=page['key'].count('/')
            group=(None,'staff','partner','editor','admin')[page['position']] if level in (1,2) else None
            page.update(guest_only=False,groups=[group] if group else [],
                        restricted=scale=='departments' and bool(group))
        base.fixture['metadata'].update(scale=scale,underlying_scale='larger',
                                       scenario=scale,role_levels=[1,2])
        base.scale=scale
        base.shape=c.validate_fixture(base.fixture)
    return base
