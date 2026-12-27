"""Matched repeat-0 controls for the remaining worker shapes changed by the trial."""
import sanity as s
def controls(seq):
    for app,mode in [('typo3_menu','adaptive'),('typo3_menu','adaptive-one'),
                     ('contao_navigation','adaptive-one'),('contao_navigation','adaptive'),
                     ('openmrs_concept_set','adaptive-one')]:
        r=s.read(s.H/'accepted'/f'fast-{app}-{mode}.json')
        assert r['passed'] and r['fast'][0]['layout']['direct']>0
        yield seq['items'].index(r['item']),'stock'
if __name__=='__main__':
    s.schedule=controls
    seq=s.setup()
    seq['sources'].append(s.ref(s.D/'controls.py'))
    s.run(seq,'control1')
