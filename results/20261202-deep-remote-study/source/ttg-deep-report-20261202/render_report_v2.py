"""White English slides from final accepted inputs only. No Jac/raw DB access.

Source authoring is safe during timing. Plotting occurs only in render(), after
the explicit accepted/frozen/quiet input handoff. No pending values are rendered.
"""
import argparse
import hashlib
import json
from pathlib import Path
import statistics

from deck import Deck,NAVY,INK,MUTED,PALE

MODES=('off','conservative','four_removed')
LABELS={'off':'TTG Off','conservative':'Conservative','four_removed':'Four statements removed'}
COLORS={'off':'#758598','conservative':'#14877c','four_removed':'#b76b31'}
STATUSES={'complete','timeout','unsupported','failed_correctness','failed_infrastructure','not_run_after_failure','invalid_fixture'}


def ref(path):
    p=Path(path).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())


def validate(data):
    assert data['schema']=='ttg-deep-remote-report-v1'
    assert all(data.get(k)is True for k in ('accepted','frozen','quiet')),'Final accepted stopped handoff required'
    assert len(data['apps'])==10 and len({a['app']for a in data['apps']})==10
    assert len(data['tpch']['queries'])==22
    assert {v['id']for v in data['variants']}==set(MODES)
    cases={c['case_id'] for c in data['cases']};assert len(cases)==len(data['cases'])
    cells=data['cells'];assert cells is not None
    assert {(c['case_id'],c['variant'])for c in cells}=={(k,m)for k in cases for m in MODES}
    assert len(cells)==len(cases)*3
    for cell in cells:
        assert cell['status']in STATUSES
        if cell['status']=='invalid_fixture':
            assert cell['n']==0 and all(v is None for v in (cell.get('metrics')or{}).values())
    invalid=[c for c in cells if c['case_id'].startswith('tpch/')and c['case_id'].endswith('/sf0001')]
    assert len(invalid)==66 and all(c['status']=='invalid_fixture'for c in invalid),'Retain all initial sf0001 query/variant cells as invalid fixture'
    for cell in cells:
        if cell['status']=='complete':
            assert cell['n']==5
            for key in ('HTTP_response_sum_ms','business_requests','data_SQL','control_SQL','total_SQL_SENT','send_ready_exchanges'):
                stat=cell['metrics'][key]
                assert stat['n']==len(stat['values'])==5
                assert stat['median']==statistics.median(stat['values'])
                assert stat['min']==min(stat['values']) and stat['max']==max(stat['values'])
    for value in data['evidence'].values():
        if isinstance(value,dict)and 'path'in value:
            assert ref(value['path'])['sha256']==value['sha256'],'Evidence drift'
    return cells


def get(cell,key):return (cell.get('metrics')or{}).get(key)


def number(stat,range_=False,integer=False):
    if stat is None:return '—'
    fmt=(lambda x:f'{x:,.0f}') if integer else (lambda x:f'{x:,.3f}')
    text=fmt(stat['median'])
    if range_:text+='\n['+fmt(stat['min'])+' – '+fmt(stat['max'])+']'
    return text


def note(deck,p,text):deck.text(p,.065,.12,text,12,width=.87,color=MUTED)


def method_pages(d,data):
    p=d.page('Deep visits with a remote database',
        'Ten new Jac applications and all 22 procedural TPC-H queries; complete outcomes, not favorable-case selection.',
        kind='Accepted study scope')
    statuses={s:sum(c['status']==s for c in data['cells'])for s in sorted(STATUSES)}
    d.card(p,.065,.48,.40,.29,'What is compared','TTG Off; current pooled, prestarted, batched Conservative; the same Conservative with exactly four worker setup statements removed.')
    d.card(p,.535,.48,.40,.29,'What is retained','Every intended case and all three variants, including timeouts, unsupported cases, correctness failures, zero activation and slowing results.')
    d.text(p,.075,.365,'Accepted outcome inventory',21,color=NAVY,weight='bold')
    d.text(p,.075,.305,'; '.join(k.replace('_',' ')+': '+str(v)for k,v in statuses.items()),18,width=.85)
    d.text(p,.075,.215,data.get('main_finding','Results below retain every accepted outcome; no universal speedup is assumed.'),18,width=.85)
    note(d,p,'Instrumented HTTP wall and SQL protocol work are measured. No CPU residual, pure network RTT, business-necessity or general concurrency-equivalence claim.')

    p=d.page('Actual topology: local Jac → SSH → owned remote PG',
        'Jac application, native Visit handlers and background workers execute locally. PostgreSQL runs on clarity1.',kind='Topology and ownership')
    d.card(p,.065,.49,.26,.26,'LOCAL Jac','HTTP client/server; native handlers; immutable enqueue; bounded background workers; local instrumentation.')
    d.card(p,.37,.49,.26,.26,'SSH forwarding','Same declared route for every variant. SQL wire traffic traverses the tunnel; this is not an isolated RTT experiment.')
    d.card(p,.675,.49,.26,.26,'REMOTE PostgreSQL','Dedicated study-owned instance on clarity1. Other users’ services and data remain outside the experiment.')
    d.arrow(p,(.33,.62),(.36,.62));d.arrow(p,(.635,.62),(.665,.62))
    d.text(p,.075,.37,'Restart only the study instance between independent samples',21,color=NAVY,weight='bold')
    d.text(p,.075,.29,'Reset fixture; import and verify; ANALYZE and compiler preparation; stop local app; restart owned PG; start local app; then execute business HTTP. Verify and persistence checks follow outside the business clock.',18,width=.85)
    note(d,p,'PostgreSQL restart clears its process buffers, not the OS page cache. First-use SSH key trust is recorded, not called independent authentication; no private credentials appear here.')

    p=d.page('Three exact variants; one explicit semantics experiment',
        'Algorithms, apps, fixture and declared pool controls remain bound to immutable runtime/config identities.',kind='Variant contract')
    d.table(p,['Variant','Worker setup / safety distinction'],[
      ['TTG Off','Native business traversal; prefetch disabled on the declared baseline.'],
      ['Conservative','Current pools + prestarted workers + batched protocol, with the baseline snapshot/setup statements.'],
      ['Four statements removed','Remove only lock_timeout, READ ONLY, SNAPSHOT import and worker PID SELECT. BEGIN remains.']],
      widths=[.25,.75],area=(.065,.37,.87,.39),size=17)
    d.text(p,.075,.30,'Experimental: fixed-data correctness does not prove concurrent snapshot equivalence.',22,width=.85,color='#a95828',weight='bold')
    d.text(p,.075,.205,'Removed statements: SET LOCAL lock_timeout; SET TRANSACTION READ ONLY; SET TRANSACTION SNAPSHOT; SELECT pg_backend_pid(). This is not a new SQL algorithm, a policy retune or a production recommendation.',16,width=.85)
    note(d,p,'Runtime baseline f4d819c; final effective manifests/config/route are cited in the accepted input. No older timing samples are pooled.')

    p=d.page('Two workload families; size and depth are different',
        'Proposed source sizes become measured cases only through accepted native correctness/capacity and plan binding.',kind='Benchmark scope')
    d.card(p,.065,.46,.40,.30,'Ten new deep-visit apps','Ordered branching trees, deep spines, mixed typed fan-out and domain reductions. Several same-type recursive handlers; heterogeneous type recurrence uses distinct instances.')
    d.card(p,.535,.46,.40,.30,'All procedural TPC-H22','Each query/scale/variant/repeat is an independent reset/restart sample. Two copied DBGEN scales; independent SQL answers, strict ordered/tolerance-aware comparison.')
    d.text(p,.075,.36,'Depth is validated by actual traversal, not total node count',21,color=NAVY,weight='bold')
    d.text(p,.075,.285,'For deep apps, compare every native FIFO key/handler trace with independent edge-derived paths. Domain depth L counts L visited domain nodes and L−1 internal edges; Root and host call-stack depth are excluded.',18,width=.85)
    note(d,p,'Trace construction and JSON response encoding remain common business work. Instance cycles/shared targets are outside these fixed deep fixtures; zero compiler activation stays visible.')


def inventory_pages(d,data):
    for start in (0,5):
        p=d.page('Deep apps: graph size and handler depth',
            'Initial fixture sizes; expected depths are explicitly distinguished from accepted native witnesses.',kind='Fixture inventory and native-depth evidence')
        rows=[]
        for app in data['apps'][start:start+5]:
            scales=app['scales']
            desc=[]
            for scale in ('moderate','larger'):
                s=scales[scale];actual=s.get('native_depth')
                depth=str(actual['max_traversed_depth'])+' actual' if actual else str(s['oracle_expected_depth'])+' expected'
                desc.append(f"{s['initial_nodes']} nodes / {s['initial_edges']} edges\nDepth {depth}")
            rows.append([app['title'],app['recursion'],*desc])
        d.table(p,['App','Actual source handler pattern','Moderate','Larger'],rows,
                widths=[.24,.30,.23,.23],area=(.055,.21,.89,.55),size=14)
        note(d,p,'Stored level alone is never the proof. Complete native FIFO trace must match fixture edges/predicates. Initial node count is not visited or final node count.')

    for start in range(0,10,2):
        p=d.page('Real visit → handler → visit chains',
            'Source-bound diagrams; arrows do not by themselves establish a compiled SQL region or measured cache service.',kind='Concrete app source diagrams')
        for app,y in zip(data['apps'][start:start+2],(.55,.23)):
            d.text(p,.065,y+.235,app['title'],20,color=NAVY,weight='bold',width=.87)
            pattern=app['diagram_chain'][:4]
            for i,kind in enumerate(pattern):
                x=.065+i*.225;measure,flag=app['types'][kind]
                p.add_artist(d.Box((x,y),.195,.17,boxstyle='round,pad=.006',transform=p.transFigure,facecolor=PALE,edgecolor=NAVY,linewidth=1.3))
                d.text(p,x+.01,y+.155,kind+'.'+kind.lower(),14,width=.175,color=NAVY,weight='bold')
                d.text(p,x+.01,y+.105,'Access '+measure+'\nAdmit '+flag+'=True\nReduce; Visit next',11,width=.175)
                if i+1<len(pattern):d.arrow(p,(x+.198,y+.085),(x+.22,y+.085))
            d.text(p,.07,y-.025,app['business'],12,width=.86)
        note(d,p,'Some patterns recur beyond four boxes; branching/multiple Visit statements remain in the real source. Independent native traces, not the diagram, establish actual depth.')

    p=d.page('TPC-H22: procedural Jac with an independent SQL oracle',
        'Research workload; not an official TPC-H qualification, throughput score or SQL-only engine comparison.',kind='TPC-H provenance and semantic contract')
    d.table(p,['Scale','Source-declared graph size','Reference contract'],[
        [s['label'],str(s['initial_nodes'])+' source rows\n'+s.get('fixture_status','unverified'),s['oracle_scope']]for s in data['tpch']['scales']],
        widths=[.15,.28,.57],area=(.065,.49,.87,.27),size=16)
    d.text(p,.075,.405,'NULL is not zero and not an empty list',21,color=NAVY,weight='bold')
    d.text(p,.075,.335,'New app-only fixes: Q6 and Q19 empty SUM → NULL; Q14 zero denominator → NULL; Q17 empty qualification → one NULL row. Inherited Q7/Q8/Q9 year and Q16/Q21 semantic repairs remain source-bound.',18,width=.85)
    d.text(p,.075,.205,'Strict comparison preserves columns, duplicate cardinality, NULLs, declared order and legal boundary ties. Integer values are exact; inherited floating absolute 1e−6 / relative 1e−9 tolerances are unchanged.',16,width=.85)
    note(d,p,'Initial SF .001 INVALID: PartSupp 800 rows / 700 unique composite keys. Retain 66 invalid_fixture cells with null timing; no deduplication or query-failure label. SF .01 passes PK/FK checks; all22 queries remain planned.')


def accounting_page(d):
    p=d.page('HTTP wall, SQL SENT and send/Ready are distinct',
        'Literal accounting retains setup, skipped statements, cancellation and overlap; it is not a pure RTT or CPU measurement.',kind='Measurement definitions')
    d.table(p,['Metric','Interpretation'],[
      ['HTTP request / workflow wall','Actual response-read completion per request; workflow HTTP sum is labelled. Setup/drain/persistence clocks remain separate.'],
      ['Data / control / TOTAL SQL SENT','Literal per-statement classification, including statements skipped after an earlier error in a sent batch. Count execution status separately.'],
      ['Actual send/Ready exchange','One real send→Ready interval per ordinary call or whole batch. Not one interval per batched statement; not TCP packet count.'],
      ['DB interval sum / union','Unique observed protocol intervals, sum versus overlap-aware union. Neither is database CPU; neither subtracts from HTTP to produce CPU.']],
      widths=[.29,.71],area=(.065,.24,.87,.52),size=16)
    note(d,p,'Each batch statement wall is null unless independently timed. Completed/error/skipped partitions and original evidence remain available; figures never duplicate the batch wait for every SQL statement.')


def result_pages(d,data):
    indexed={(c['case_id'],c['variant']):c for c in data['cells']}
    for family in ('deep','tpch'):
        cases=[c for c in data['cases']if c['family']==family]
        for start in range(0,len(cases),2):
            group=cases[start:start+2]
            p=d.page(('Deep apps' if family=='deep' else 'TPC-H')+': complete outcome matrix',
                'Fresh n5 medians [full range] where complete; terminal/missing measurements remain explicit.',kind='Accepted primary outcomes • all variants')
            rows=[]
            for case in group:
                for mode in MODES:
                    c=indexed[case['case_id'],mode]
                    n_http=str(c['n'])+' / '+number(get(c,'business_requests'),integer=True)
                    rows.append([case['title']+'\n'+case['scale'],LABELS[mode],n_http,
                        number(get(c,'HTTP_response_sum_ms'),range_=True),number(get(c,'data_SQL'),integer=True),
                        number(get(c,'control_SQL'),integer=True),number(get(c,'total_SQL_SENT'),integer=True),
                        number(get(c,'send_ready_exchanges'),integer=True),c['status'].replace('_',' ')])
            d.table(p,['Case / scale','Variant','n / HTTP','HTTP sum ms\nmedian [range]','Data','Control','SENT','Ready','Status'],
                rows,widths=[.18,.16,.075,.22,.065,.075,.075,.07,.085],area=(.045,.205,.91,.56),size=12)
            note(d,p,'Separate column medians need not add; per-sample data + control = TOTAL SENT. Warmup excluded. A dash is unmeasured/not applicable, never an invented zero.')


def request_pages(d,data):
    indexed={(c['case_id'],c['variant']):c for c in data['cells']}
    cases=[c for c in data['cases']if c['expected_HTTP']>1]
    for start in range(0,len(cases),2):
        p=d.page('First HTTP versus later HTTP within a workflow',
            'Five independent workflows per complete cell. Later is the sum of remaining business requests, not a CPU residual.',kind='Accepted primary per-request wall')
        rows=[]
        for case in cases[start:start+2]:
            for mode in MODES:
                c=indexed[case['case_id'],mode]
                rows.append([case['title']+' / '+case['scale'],LABELS[mode],
                    number(get(c,'first_HTTP_ms'),range_=True),number(get(c,'later_HTTP_sum_ms'),range_=True),c['status'].replace('_',' ')])
        d.table(p,['Case','Variant','First HTTP ms\nmedian [range]','Later HTTP sum ms\nmedian [range]','Status'],
                rows,widths=[.26,.19,.22,.22,.11],area=(.055,.23,.89,.53),size=13)
        note(d,p,'Each TPC-H sample has one query HTTP and no later business request. First request includes natural authentication/session lookup after PG restart; setup and excluded warmup are labelled separately.')


def diagnostics_pages(d,data):
    items=data.get('diagnostics')or[]
    if not items:
        p=d.page('Slow results are retained; causes require separate evidence',
            'No diagnostic values or causal explanation are fabricated from aggregate timing.',kind='Diagnostic scope')
        d.bullets(p,[('What the primary matrix establishes','HTTP changes, literal SQL work and actual send/Ready counts under the declared reset/route/runtime regime.'),
          ('What a separate diagnosis can establish','Observed job/setup/bind/wire/publication/consumer chronology or a selected actual SQL plan, with instrumentation scope and same-state limits.'),
          ('What is not inferred','CPU from wall−DB, pure RTT from a batch interval, timely cache service from publication, or concurrent equivalence from fixed-data correctness.')],gap=.18)
        return
    for item in items:
        p=d.page(item['title'],item['scope'],kind='Separate accepted diagnostic; not primary n5')
        d.bullets(p,[('Measured observation',item['observation']),('Source interpretation',item['interpretation']),('Limitations',item['limitations'])],gap=.18)
        note(d,p,'Evidence: '+', '.join(r.get('label',Path(r['path']).name)for r in item['refs']))


def provenance_page(d,data):
    p=d.page('Reproduction, correctness and interpretation limits',
        'Immutable source/config, actual remote lifecycle and strict business oracles bind the final report.',kind='Evidence and reproducibility')
    d.bullets(p,[('Apps and fixtures','Fixed ten apps, moderate/larger identities, independent FIFO/depth/domain oracle; complete physical nodes, root attachment, direction and owners verified.'),
      ('TPC-H and runtime','All 22 procedural query identities, copied DBGEN/SQL answers, strict NULL/order/tolerance comparison; baseline and exact experimental delta manifests.'),
      ('Actual lifecycle and failures','Per-independent-sample fixture reset and owned PG stop/start receipts; local Jac source-after and accepted output/state proofs. No unrelated remote service or OS cache reset.')],gap=.18)
    note(d,p,'Source baseline '+data['baseline_commit'][:12]+'; execution '+data['execution_date']+'. Full primary vectors, perRPCs, terminal outcomes and artifact hashes are retained in figure-inputs.json and the accepted evidence chain.')


def render(input_path,output,previews=False):
    data=json.loads(Path(input_path).read_text());validate(data)
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=False)
    deck=Deck(output,{'recorded_date':data['execution_date']},previews)
    method_pages(deck,data);inventory_pages(deck,data);accounting_page(deck)
    result_pages(deck,data);request_pages(deck,data);diagnostics_pages(deck,data);provenance_page(deck,data)
    pdf=deck.save()
    (output/'figure-inputs.json').write_text(json.dumps(data,indent=2)+'\n')
    (output/'layout-checks.json').write_text(json.dumps(deck.checks,indent=2)+'\n')
    artifacts=[pdf,output/'figure-inputs.json',output/'layout-checks.json']+sorted(output.glob('slide-*.png'))
    manifest=dict(passed=True,pdf=ref(pdf),pages=len(deck.pages),inputs=ref(input_path),
        renderer=ref(__file__),deck_primitives=ref(Path(__file__).with_name('deck.py')),
        artifacts=[ref(p)for p in artifacts],matplotlib=deck.matplotlib_version)
    path=output/'manifest.json';path.write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(dict(pdf=manifest['pdf'],pages=manifest['pages'],manifest=ref(path))))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--inputs',required=True);parser.add_argument('--output',required=True);parser.add_argument('--previews',action='store_true')
    args=parser.parse_args();render(args.inputs,args.output,args.previews)
