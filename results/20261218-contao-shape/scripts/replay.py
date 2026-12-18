"""Offline tree expansion estimate only. No SQL, timing or policy changes."""
import csv
import json
import sys
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root/'jaseci_external_tools'), str(root/'jac-ttg/jac/jaclang/runtime')]
from conditional_candidate_ports.contao_navigation import prepare as app
from ttg_visit_region_runtime import VisitRegionTrace, context_key
from ttg_sqlregion import VisitCountModel

cert = dict(source_digest="isolated-contao",model_inputs=['member','show_protected','max_level'],
            visits=[dict(ability='display',rule_id=0)],depth_profile=True,max_depth=64)

def replay(scale, fixture=None):
    f = app.make_fixture(scale) if fixture is None else fixture
    app.validate_fixture(f)
    data, kids = app.tree_tables(f, "NavPage", "NavChild")
    children = {k:[x['key'] for x in kids[k] if x['published'] and not x['hidden']] for k in data}
    model = VisitCountModel()
    for w in range(6):
        for op in app.operations(scale):
            body = op['body']
            tr = VisitRegionTrace(cert, model, context_key(cert,body))
            means, ns = tr.profile()
            pooled = model.estimate(tr.execution_key(0))
            fallback = pooled.mean if pooled.samples >= model.min_samples else -1.0
            # Tree-only analogue of recursive SQL. Reached sources also fetch
            # the next layer of payloads, including targets that never expand.
            def expand(one):
                reach, payload = set(), set()
                level, layer, weight = 0, ['root'], 1.0
                while layer:
                    reach.update(layer)
                    targets = [dst for src in layer for dst in children[src]]
                    payload.update(targets)
                    m = means[level] if level < len(means) else fallback
                    weight *= 1.0 if one or m < 0 else m
                    if weight < 0.2:
                        break
                    layer = targets
                    level += 1
                assert len(reach)<=2048
                return reach,payload
            learn,pp = expand(False)
            all_sources,all_payload = expand(True)
            # Only after the prediction, use the reference output to replay native
            # entries and batch probes. A probe reads all siblings' child lists.
            output = app.reference(f,op)['rows']
            allowed = {row['page'] for row in output}
            demands,sites = set(),set()
            def native(k,depth):
                tr.entry('display')
                if depth and (k not in allowed or not children[k] or
                              (body['max_level'] and depth>=body['max_level'])):
                    return
                sites.add(k)
                demands.add(k)
                demands.update(children[k])
                tr.inserted(len(children[k]))
                tr.confirm(0)
                for c in children[k]:
                    native(c,depth+1)
            native('root',0)
            feedback=tr.finish(True)
            assert not feedback['censored']
            need = {dst for src in demands for dst in children[src]}
            yield dict(scale=scale,pages=len(data),workflow=w,operation=op['op_id'],
                       output=len(output),native_sites=len(sites),activations=feedback['activations'],
                       adaptive_paths=len(learn),one_paths=len(all_sources),
                       adaptive_payload=len(pp),one_payload=len(all_payload),needed_targets=len(need),
                       missing_targets=len(need-pp),missing_sites=len(sites-learn),
                       missing_batch_sources=len((demands-sites)-learn),
                       means=json.dumps(means),samples=json.dumps(ns))

if __name__ == '__main__':
    records=[r for scale in app.SIZES for r in replay(scale)]
    index={(r['workflow'],r['operation']):r for r in records if r['scale']=='moderate'}
    seen=set()
    with (root/'jaseci_external_tools/results/20261218-menu-sanity/requests.csv').open() as f:
        for x in csv.DictReader(f):
            if x['app']!='contao_navigation' or x['version']!='trial2' or x['mode'] not in ('adaptive','adaptive-one'):
                continue
            key=int(x['workflow']),x['operation']
            r=index[key]
            prefix='adaptive' if x['mode']=='adaptive' else 'one'
            for a,b in [('paths',prefix+'_paths'),('payloads',prefix+'_payload'),('site_executions','native_sites'),('activations','activations')]:
                assert int(x[a])==r[b], (x['mode'],key,a,x[a],r[b])
            if prefix=='adaptive':
                coeff=json.loads(x['coefficients'])[0]
                assert coeff['depth_means']==json.loads(r['means']) and coeff['depth_samples']==json.loads(r['samples'])
            seen.add((key,prefix,x['repeat']))
    assert len(seen)==180
    print('moderate matched requests',len(seen))
    for scale in app.SIZES:
        print(scale)
        for op in ['total']+[x['op_id'] for x in app.operations(scale)]:
            rows=[r for r in records if r['scale']==scale and r['workflow']>=3 and (op=='total' or op==r['operation'])]
            print(op, rows[0]['pages'],*(round(sum(r[k] for r in rows)/3,1) for k in ('output','native_sites','adaptive_paths','one_paths','adaptive_payload','one_payload','needed_targets','missing_targets','missing_sites','missing_batch_sources')))
    if len(sys.argv)>1:
        with Path(sys.argv[1]).open('x') as f:
            writer=csv.DictWriter(f,fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
