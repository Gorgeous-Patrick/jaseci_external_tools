"""Classify verified protocol exchanges and plot five-arm, four-component stacks.

Not a SQL-statement counter or packet RTT measurement. Unknown SQL is fatal.
Run --help for the portable input/output interface. See README-zh.md for the
exchange evidence schema and the reviewed view-semantics registry.
"""
import argparse,collections,csv,gzip,hashlib,json,math,re,statistics
from pathlib import Path
CATEGORIES=('id','payload','combined','control')
ARMS=('sequelize','reformulator','jac-off','jac-base-wait','jac-adaptive-wait')
ARM_LABELS=('S','R','J','B','A')
COLORS=('#48677e','#c26b36','#518879','#b8bec5')
LABELS=('ID / relationship only','Standalone payload','Relationship + attributes','Standalone control')

def classify_statement(sql,views):
    s=' '.join(sql.strip().split());u=s.upper()
    if re.fullmatch(r'(?:START TRANSACTION|BEGIN(?: ISOLATION LEVEL (?:REPEATABLE READ|SERIALIZABLE)(?: READ ONLY)?)?|COMMIT|ROLLBACK|DISCARD ALL);?',u):return 'control','transaction/session'
    if re.fullmatch(r"SET (?:LOCAL lock_timeout = '\?'|TRANSACTION READ ONLY|TRANSACTION SNAPSHOT '\?');?",s,re.I):return 'control','session/snapshot'
    if re.fullmatch(r'SELECT pg_(?:export_snapshot|backend_pid)\(\);?',s,re.I):return 'control','snapshot/worker identity'
    if re.fullmatch(r'SELECT doc FROM identity_users WHERE user_id = :u;?',s,re.I):return 'control','authentication'
    if re.match(r'SELECT a\.id, a\.kind, a\.arch_type,',s) and 'a.props' in s and re.search(r'FROM anchors a WHERE a.id = ANY\(',s):return 'payload','anchor materialization by known IDs (including root objects)'
    if re.match(r'SELECT n\d+\.id, e\d+\.id FROM unnest\(',s):return 'id','native path returns node/edge IDs'
    if u.startswith('WITH RECURSIVE') and 'paths ORDER BY origin_id,rule_id,ord LIMIT' in s and 'AS source_props' in s and 'target_props' in s:return 'combined','recursive path also projects source/target properties for validation'
    if u.startswith('WITH RECURSIVE') and re.search(r'AS "_set" \("origin_id", "target_id", "edge_id", "arch_type", "arch_module", "ord", "arity", "source_props", "target_props", "source_type", "source_module", "rule_id"\) ORDER BY',s):return 'combined','compiled recursive result projects source/target properties for validation'
    if u.startswith('SELECT * FROM') and s.endswith('ORDER BY "slot" ASC, "ord" ASC') and 'AS "_set" ("slot", "origin_id", "target_id", "edge_id", "arch_type", "arch_module", "ord", "arity")' in s:return 'id','compiled finite path output IDs, types and ordinality only'
    if u.startswith('SELECT'):
        v=re.search(r'FROM "(\w+)"',s)
        if v and v[1] in views:
            projection=s[7:v.start()].strip()
            if not re.fullmatch(r'"\w+"(?:, "\w+")*',projection):raise ValueError('Unreviewed view projection: '+projection)
            fields=set(re.findall(r'"(\w+)"',projection))
            metadata={'id','edge_id','owner_id','parent_id','member_id','user_id','child_id','seq','node_type'}
            has_attributes=bool(fields-metadata)
            return (views[v[1]]['category'] if has_attributes else 'id'),'reviewed view '+v[1]+'; projected fields: '+','.join(sorted(fields))
    raise ValueError('Unrecognized SQL: '+s[:250])

def classify_exchange(statements,views):
    if not statements:raise ValueError('Empty exchange')
    classified=[classify_statement(s,views)for s in statements]
    data={c for c,_ in classified}-{ 'control' }
    if not data:cat='control'
    elif len(data)==1:cat=next(iter(data))
    else:cat='combined'
    return cat,[reason for _,reason in classified]

_strict_classify_exchange=classify_exchange
def classify_exchange(statements,views):
    try:return _strict_classify_exchange(statements,views)
    except ValueError:
        # Exact reviewed current JDrive batch. Preserve fail-closed unknown SQL.
        assert hashlib.sha256(json.dumps(statements).encode()).hexdigest()=='ae1e4e13f17984a1d01a1963216d4591d63e569eefcca5ad4fe0186aa133b410'
        assert all(classify_statement(s,views)[0]=='control' for s in statements[:-1])
        assert statements[-1].startswith('WITH RECURSIVE') and 'AS "source_props"' in statements[-1] and 'AS "target_props"' in statements[-1]
        return 'combined',['Exact reviewed JDrive relationship output includes source and target attributes.']

def csvwrite(path,rows):
    with path.open('w',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(key for row in rows for key in row)));w.writeheader();w.writerows(rows)

def analyze(source,registry,out,expected=None):
    views=json.loads(registry.read_text())['views'];apps=[];process=[];requests=[];workflows=[];audit={};seen=set()
    provenance_by_group={}
    stream=gzip.open(source,'rt') if source.suffix=='.gz' else source.open()
    for line in stream:
        r=json.loads(line);app=r['app'];cell=r['cell'];arm=cell['arm'];rep=cell['repeat'];assert arm in ARMS
        assert (app,arm,rep) not in seen;seen.add((app,arm,rep))
        if app not in apps:apps.append(app)
        provenance=r.get('provenance',{})
        key=(app,arm)
        assert key not in provenance_by_group or provenance_by_group[key]==provenance
        provenance_by_group[key]=provenance
        classified={}
        for sid,ss in r['shapes'].items():
            assert sid==hashlib.sha256(json.dumps(ss).encode()).hexdigest()
            cat,reasons=classify_exchange(ss,views);classified[sid]=cat
            audit.setdefault(sid,dict(shape=sid,category=cat,sql=ss,reasons=reasons,example=r['examples'][sid],archive=r['archive'],verified_members=r['verified_members']))
        rc={rid:collections.Counter()for rid in r['requests']}
        for c in r['counts']:
            rid=c['request_id'];n=c['exchanges'];assert n>0 and c['role']in ('foreground','background_prefetch')
            k=classified[c['shape']];rc[rid][k]+=n;rc[rid]['ready_messages']+=n;rc[rid]['sql_sent']+=n*len(r['shapes'][c['shape']]);rc[rid]['sql_error']+=n*c['error_statements'];rc[rid]['sql_skipped']+=n*c['skipped_statements'];rc[rid][c['role']]+=n
        wf=collections.defaultdict(collections.Counter)
        for rid,m in r['requests'].items():
            assert m['phase']=='evaluation'
            c=rc[rid];assert sum(c[k]for k in CATEGORIES)==c['ready_messages']
            req=dict(app=app,arm=arm,repeat=rep,request_id=rid,**m,**{k:c[k]for k in (*CATEGORIES,'ready_messages','sql_sent','sql_error','sql_skipped','foreground','background_prefetch')});requests.append(req);wf[m['workflow']].update(c)
        assert len(wf)==r.get('provenance',{}).get('evaluation_workflows_per_process',8)
        for wi,c in sorted(wf.items()):workflows.append(dict(app=app,arm=arm,repeat=rep,workflow=wi,**{k:c[k]for k in (*CATEGORIES,'ready_messages','sql_sent','sql_error','sql_skipped')}))
        process.append(dict(app=app,arm=arm,repeat=rep,**{k:statistics.mean(c[k]for c in wf.values())for k in (*CATEGORIES,'ready_messages','sql_sent','sql_error','sql_skipped')}))
    aggregate=[]
    for app in apps:
        for arm in ARMS:
            pp=sorted([p for p in process if p['app']==app and p['arm']==arm],key=lambda p:p['repeat'])
            if not pp:
                aggregate.append(dict(app=app,arm=arm,status='no_valid_transformation'if arm=='reformulator'else'not_measured',n_processes=0,**{k:None for k in CATEGORIES},ready_messages=None,minimum=None,maximum=None,process_totals=[]));continue
            assert [p['repeat']for p in pp]==[0,1,2]
            totals=[p['ready_messages']for p in pp]
            aggregate.append(dict(app=app,arm=arm,status='measured',n_processes=3,**{k:statistics.mean(p[k]for p in pp)for k in CATEGORIES},ready_messages=statistics.mean(totals),minimum=min(totals),maximum=max(totals),process_totals=totals))
    for row in aggregate:row.update(provenance_by_group.get((row['app'],row['arm']),{}))
    checks=0
    if expected:
        prior=json.loads(expected.read_text())['evaluation'];by={(x['app'],x['arm']):x for x in prior}
        assert set(by)=={(x['app'],x['arm'])for x in aggregate if x['status']=='measured'}
        for x in aggregate:
            if x['status']!='measured':continue
            p=by[(x['app'],x['arm'])];assert math.isclose(x['ready_messages'],p['ready_messages'],abs_tol=1e-9)
            ps=[r for r in process if (r['app'],r['arm'])==(x['app'],x['arm'])]
            for key in ('sql_sent','sql_error','sql_skipped'):assert math.isclose(statistics.mean(r[key]for r in ps),p[key],abs_tol=1e-9)
            assert all(math.isclose(a,b,abs_tol=1e-9)for a,b in zip(x['process_totals'],p['process_ready_messages']));checks+=1
    out.mkdir(parents=True,exist_ok=True)
    for name,rows in [('requests.csv',requests),('workflows.csv',workflows),('process-means.csv',process),('stacks.csv',aggregate)]:csvwrite(out/name,rows)
    (out/'classification-audit.json').write_text(json.dumps(list(audit.values()),indent=2))
    result=dict(passed=True,unit='Observed PostgreSQL protocol exchanges (ReadyForQuery), not packet-measured RTT',phase='evaluation',aggregation='sum requests within workflow; mean declared evaluation workflows per process; equal mean3 processes; preserve per-bar batches',adaptive_wait=True,apps=apps,arms=list(ARMS),rows=aggregate,cells=len(process),requests=len(requests),workflows=len(workflows),unknown_sql=0,matched_prior_groups=checks,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),registry_sha256=hashlib.sha256(registry.read_bytes()).hexdigest())
    (out/'summary.json').write_text(json.dumps(result,indent=2));return result

def plot(data,out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    from matplotlib.ticker import StrMethodFormatter
    plt.rcParams.update({'font.size':9,'pdf.fonttype':42})
    arms = tuple(data.get('arms', ARMS))
    categories = tuple(data.get('categories', CATEGORIES))
    colors = (*COLORS, '#944a66') if 'write' in categories else COLORS
    category_labels = (*LABELS, 'Contains a write') if 'write' in categories else LABELS
    six_arms = len(arms) == 6
    arm_labels = (*ARM_LABELS, '1') if six_arms else ARM_LABELS
    spacing = .85 / len(arms)
    by={(r['app'],r['arm']):r for r in data['rows']}
    names={'openmrs_concept_set':'OpenMRS','erpnext_cost_rollup':'ERPNext','keycloak_attribute_inheritance':'Keycloak','openfga_check':'OpenFGA','daytrader':'DayTrader','jdrive':'JDrive','atlas_lineage':'Atlas','assembly_bom':'Assembly BOM','jdrive_rw':'JDrive RW','openfga_rw':'OpenFGA RW','typo3_menu':'TYPO3','contao_navigation':'Contao'}
    apps = data['apps']
    per_panel = 7
    timing_comparison = data.get('schema') == 'visitweave-large-db-fig7-six-position-v1'
    if timing_comparison:
        from plot_large_db_time import APPS as timing_apps
        measured = {app for app in apps if by[app, 'reformulator']['status'] == 'measured'}
        if measured != set(timing_apps):
            raise ValueError("Reformulator comparison and timing figure cover different workloads")
        apps = list(timing_apps)
        names = timing_apps
        per_panel = len(apps)
    panels = math.ceil(len(apps) / per_panel)
    fig, axes = plt.subplots(panels, 1, figsize=(11, 3.2 * panels + .7), squeeze=False)
    ymax = max(by[app, arm]['maximum'] or 0 for app in apps for arm in arms) * 1.16
    for pi,ax in enumerate(axes[:,0]):
        subset=apps[pi*per_panel:(pi+1)*per_panel]
        for ai,app in enumerate(subset):
            for j,arm in enumerate(arms):
                x=ai+(j-(len(arms)-1)/2)*spacing;r=by[(app,arm)]
                if r['status']!='measured':
                    mark = 'Pend.' if r['status']=='pending_aggregation' else 'N/A'
                    ax.text(x,ymax*.018,mark,rotation=90,ha='center',va='bottom',fontsize=6,color='#666666')
                else:
                    bottom=0
                    for k,col in zip(categories,colors):ax.bar(x,r[k],bottom=bottom,width=spacing*.94,color=col);bottom+=r[k]
                    ax.errorbar(x,bottom,yerr=[[bottom-r['minimum']],[r['maximum']-bottom]],fmt='none',ecolor='#262626',elinewidth=.65,capsize=1.1)
                ax.text(x,-.033,arm_labels[j],transform=ax.get_xaxis_transform(),ha='center',va='top',fontsize=7)
        ax.set_xticks(range(len(subset)),[names.get(a,a.replace('_',' ').capitalize())for a in subset],rotation=0,fontsize=8);ax.tick_params(axis='x',pad=21,length=0)
        ax.set_ylim(0,ymax);ax.set_xlim(-.55,len(subset)-.45);ax.set_ylabel('Protocol exchanges / workflow')
        ax.yaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'));ax.grid(axis='y',linewidth=.5,color='#d6dce0');ax.set_axisbelow(True);ax.spines[['top','right']].set_visible(False)
    fig.legend(handles=[Patch(color=c,label=l)for c,l in zip(colors,category_labels)],loc='upper center',ncol=len(categories),frameon=False,bbox_to_anchor=(.5,.995))
    fig.text(.5,.025,'S: Sequelize   R: Reformulator   J: Jac Off   B: VisitWeave Base + wait   A: VisitWeave Adaptive + wait'+('   1: Assume One Execution per Call' if six_arms else ''),ha='center',fontsize=8)
    if not timing_comparison:
        fig.text(.5,.006,('N/A: output failed validation. Whiskers: range of three process means.' if six_arms else 'N/A: invalid or unmeasured external arm. Range: 3 process means.'),ha='center',fontsize=7)
    fig.subplots_adjust(top=.90 if timing_comparison else .92,
                        bottom=.22 if timing_comparison else .12,hspace=.38,left=.075,right=.99)
    for ext in ('pdf','png','svg'):fig.savefig(out/('database-exchanges.'+ext),dpi=180)
    plt.close(fig)

def validate_large_db(data):
    arms = (*ARMS, 'jac-adaptive-one-wait')
    expected = {(app, arm) for app in data['apps'] for arm in arms}
    actual = {(r['app'], r['arm']) for r in data['rows']}
    if tuple(data['arms']) != arms or actual != expected or len(data['rows']) != len(expected) or data.get('unknown_sql'):
        raise ValueError('Unexpected protocol exchange matrix or unclassified SQL')
    categories = tuple(data['categories'])
    if categories != (*CATEGORIES, 'write'):
        raise ValueError(f'Unexpected exchange categories: {categories}')
    for row in data['rows']:
        status = row['status']
        if status in ('pending_aggregation', 'semantic_invalid'):
            if row['ready_messages'] is not None:
                raise ValueError(f'Unexpected exchange count on {status} row')
            continue
        if status != 'measured' or row['n_processes'] != 3:
            raise ValueError(f'Unexpected read-only exchange result: {row}')
        points = row['process_totals']
        totals = (sum(row[k] for k in categories), statistics.mean(points), min(points), max(points))
        expected_totals = (row['ready_messages'], row['ready_messages'], row['minimum'], row['maximum'])
        if len(points) != 3 or not all(math.isclose(x, y, abs_tol=1e-8) for x,y in zip(totals, expected_totals)):
            raise ValueError(f'Inconsistent protocol totals: {row}')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--summary',type=Path,default=Path(__file__).resolve().parents[1]/'evidence/current-database-exchanges.json')
    p.add_argument('--input',type=Path,help='Optional verified SQL-shape JSONL or JSONL.gz for automatic reclassification')
    p.add_argument('--registry',type=Path,default=Path(__file__).resolve().parents[1]/'evidence/current-database-view-semantics.json')
    p.add_argument('--expected-counts',type=Path)
    p.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[1]/'figures')
    args=p.parse_args()
    reference=json.loads(args.summary.read_text())
    data=analyze(args.input,args.registry,args.output,args.expected_counts) if args.input else reference
    statuses={(r['app'],r['arm']):r['status'] for r in reference['rows']}
    for row in data['rows']:
        if row['status']!='measured':row['status']=statuses[(row['app'],row['arm'])]
    if data.get('schema') in ('visitweave-large-db-early-fig7-data-v1', 'visitweave-large-db-fig7-six-position-v1'):
        validate_large_db(data)
    else:
        assert data['passed'] and len(data['rows'])==5*len(data['apps']) and data['unknown_sql']==0
    args.output.mkdir(parents=True,exist_ok=True);plot(data,args.output)
if __name__=='__main__':main()
