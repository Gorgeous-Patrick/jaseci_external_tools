from pathlib import Path
import csv,sys,itertools,json,re,statistics,hashlib,collections
D=Path('dbt')
APPS='typo3_menu contao_navigation'.split()
MODES='seq ref off base adaptive one'.split()
MEAN=statistics.mean
cats='control root start relation snapshot worker mutation'.split()
def cat(e,js,app,n):
 s=e['sqls'][0].strip()
 if js:
  if s.startswith(('START TRANSACTION','COMMIT')):return 'control'
  assert s.startswith('SELECT'),s
  n[0]+=1
  return 'start' if n[0]==1 else 'relation'
 if e['batch'] and len(e['sqls'])>1:
  assert any('WITH ' in x for x in e['sqls']),e
  return 'worker'
 if s.startswith(('SELECT doc','BEGIN ','COMMIT','SET LOCAL','DISCARD ALL')):return 'control'
 if s.startswith('SELECT a.id, a.kind'):
  n[0]+=1
  return 'root' if n[0]<=3 else 'start'
 if s.startswith(('SELECT e.id FROM anchors e WHERE e.src=', 'INSERT INTO')):return 'mutation'
 if s.startswith('SELECT pg_export_snapshot()'):return 'snapshot'
 if s.startswith(('WITH vw_paths','SELECT n1.id')):return 'relation'
 raise AssertionError(s)
def overlap(intervals):
 end=0;total=0
 for s,t in sorted(intervals):
  assert t>s
  total+=max(0,t-max(s,end));end=max(t,end)
 return total/1e6
def sqltoken(s):
 return s.lstrip().split()[0].strip(';').upper()
def dump(dest,name,rows):
 with open(dest/name,'x') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]))
  w.writeheader();w.writerows(rows)
