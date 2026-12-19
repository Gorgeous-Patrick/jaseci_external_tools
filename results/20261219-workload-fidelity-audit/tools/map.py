from pathlib import Path
import json,hashlib,shutil,subprocess,re
A=Path(__file__).resolve().parents[1]; W=A.parent; J=W/'jaseci_external_tools'; M=W/'project-notes/measurements'; H=M/'visitweave-full-20261219';P=W.parent/'TTG-VLDB'
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def git(p,*args):return subprocess.check_output(['git','-C',p,*args],text=True).strip()
spec=[
('DT','DayTrader','daytrader','WASdev/sample.daytrader7','TradeServletAction.doPortfolio → TradeAction → TradeDirect, portfolio.jsp','PortfolioRead'),
('MRS','OpenMRS','openmrs_concept_set','openmrs/openmrs-core','ConceptServiceImpl.getConceptsByConceptSet → explodeConceptSetHelper → HibernateConceptDAO.getConceptSetsByConcept','ConceptSetRead'),
('KC','Keycloak','keycloak_attribute_inheritance','keycloak/keycloak','KeycloakModelUtils.resolveAttribute → GroupAdapter','AttributeRead'),
('ERP','ERPNext','erpnext_cost_rollup','frappe/erpnext','bom.py get_op_cost_from_sub_assemblies → _get_unit_operating_cost','CostRollup → CostCollect → assemble.py'),
('FGA','OpenFGA','openfga_check','openfga/openfga','Check → internal/graph/check.go LocalChecker.ResolveCheck','PermissionCheck → PermissionVisit'),
('AT','Apache Atlas','atlas_lineage','apache/atlas','LineageREST.getLineageGraph → EntityLineageService','AtlasLineageRead → AtlasLineageCollect → assemble.py'),
('T3','TYPO3','typo3_menu','TYPO3/typo3','AbstractMenuContentObject.php subMenu','TypoMenuRead → TypoMenuVisit'),
('CT','Contao','contao_navigation','contao/contao','ModuleNavigation.php → Module.php renderNavigation','ContaoNavigation → NavigationVisit')]
if (A/"SOURCE_MAP.md").exists():raise SystemExit("Initial mapping exists. See tools/assemble.py for supplements.")
def copy(p,t):
 t.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(p,t)
bib=(P/'references.bib').read_text()
out=['# 源码对应与审查基线','',f'以 2026-12-19 Full19 的原始工作目录为准。J = {J}，M = {M}，H = M/visitweave-full-20261219，P = {P}。P HEAD {git(P,"rev-parse","HEAD")}，工作树含覆盖交付，非纯 HEAD。P/sections/07-evaluation.tex:15–44、references.bib 定义范围与引用；只取八项只读业务。J HEAD {git(J,"rev-parse","HEAD")}。下表移植提交指 app/server.jac 最近内容提交；运行副本以 SHA256 为准。', '', '运行时仓库 jac-ttg@'+read(H/'e2e17-v3.json')['commit']+'，实际快照 M/visitweave-recursive-wait-20261219/candidate/jac，含大库容量覆盖。直接使用 PostgreSQL 18.6，clarity1 专用库；存储实现 jaclang/data/impl/store.impl.jac。两段控制器见 reproduction/visitweave-full-20261219/{batch_v3,phases_s2,runtime_check}.py。详见 evidence/bindings.json。','', '上游依据论文固定 URL。菜单仅能确认事后复核提交，无法确定初移植时的分支头。链接定位所取源码，非上游部署证据。','']
bind={}
for code,name,app,repo,entry,jentry in spec:
 rev=re.search('github.com/'+repo+'/(?:tree|blob)/([0-9a-f]{40})',bib)[1]
 menu=code in ('T3','CT')
 root=J/('daytrader_visit_suite' if code=='DT' else ('conditional_candidate_ports/' if menu else 'conditional_business_suite/')+app); src=root/'app/server.jac'
 if menu:
  b=M/'visitweave-menu-large-20261218'; p=b/'binding.json'; d=b/'capture'/('departments' if code=='CT' else app)/'formal-fixture-app'
 else:
  p=Path(read(H/'accepted'/(app+'-main-00.json'))['item']['parent']['path'])
  d=next(Path(x['path']).parent for x in read(p)['sources'] if 'formal-fixture-app/server.jac' in x['path'])
 source={x['path']:x['sha256'] for x in read(p)['sources']}; f=d/'server.jac'
 assert sha(f)==source[str(f)],f
 assert f.read_text().startswith(src.read_text().rstrip()),app
 sub=git(J,'log','-1','--format=%H','--',src.relative_to(J));assert subprocess.check_output(['git','-C',J,'show',sub+':'+str(src.relative_to(J))])==src.read_bytes()
 fs={};u=A/'upstream'/code
 for t in [*d.glob('*.py'),f,d/'expected.json',d/'dataset/fixture.json',src,*root.glob('*.py'),p]:
  if t.exists():
   if str(t) in source:assert sha(t)==source[str(t)]
   fs[str(t.relative_to(W))]=dict(sha256=sha(t),bound=str(t) in source)
   if t.parent==d:copy(t,A/'evidence'/code/t.name)
 if code in ['DT','MRS','KC']:
  lib=J/'daytrader_visit_suite/provenance/upstream' if code=='DT' else J/'conditional_app_candidates/upstream'/repo
  for t in lib.rglob('*'):
   if t.is_file():copy(t,u/t.relative_to(lib))
 if code=='AT':
  for x in read(root/'provenance.json')['sources']:copy(root/x['local'],u/x['path'])
 if code in ('ERP','FGA'):copy(root/'upstream-source.txt',u/('erpnext/manufacturing/doctype/bom/bom.py' if code=='ERP' else 'internal/graph/check.go'))
 if code=='T3':copy(b/'upstream/TYPO3.php',u/'typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php')
 if code=='CT':
  for n in ('Module.php','ModuleNavigation.php'):copy(b/'upstream'/n,u/'core-bundle/contao/modules'/n)
 bind[code]=dict(name=name,app=app,repo=repo,commit=rev,jac_commit=sub,root=str(root.relative_to(J)),fixture=str(d.relative_to(M)),plan=str(p.relative_to(M)),files=fs)
 out += ['## '+code+' · '+name,'',f'- [{repo}@{rev}](https://github.com/{repo}/tree/{rev}) · {entry}。本地 [上游摘录](upstream/{code}/)。',f'- J/{root.relative_to(J)}/app/server.jac @ {sub} · {jentry}。参测 [server.jac](evidence/{code}/server.jac) SHA256 {sha(f)}，业务前缀逐字核对通过。',f'- 清单 M/{p.relative_to(M)}。部署 M/{d.relative_to(M)}，含 dataset/fixture.json、expected.json、native_suite.py 和图类型声明。','- 生成与校验 J/'+str(root.relative_to(J))+'/{'+', '.join(t.name for t in sorted(root.glob('*.py')) if t.name!='__init__.py')+'}。'+('另查 conditional_candidate_ports/common.py、test_candidates.py、M/visitweave-menu-large-20261218/binding.json 指向的实际形状模块。' if menu else ''),'']
(A/'SOURCE_MAP.md').write_text('\n'.join(out))
(A/'evidence/bindings.json').write_text(json.dumps(bind,indent=2))
