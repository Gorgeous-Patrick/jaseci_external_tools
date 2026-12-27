import unittest,json,types,sys
from inline_rows import decode,project,OUT,PATH,MARK,TAIL
def parse(r):
    return types.SimpleNamespace(id=r[0],props=json.loads(r[9]),raw=r)
def row(e,ord):
    return ('origin','node',e,'T','m',ord,2,'{}','{"archetype":{"allowed":false}}','S','m',0,'NodeAnchor','fp','root',None,None,False,42)
class Tests(unittest.TestCase):
    def test_occurrences(self):
        paths,objects=decode([row('b',1),row('a',2)],parse)
        self.assertEqual([r[2] for r in paths],['b','a'])
        self.assertEqual(len(objects),1)
        self.assertEqual(objects['node'].raw,('node','NodeAnchor','T','m','fp','root',None,None,False,row('a',2)[8],42,None))
        self.assertIs(paths[0][8],objects['node'].props)
        self.assertIs(paths[1][8],objects['node'].props)
    def test_empty(self):
        for i in (-1,0):
            empty=('origin',None,None,None,None,None,None,'{}',None,'S','m',i)+(None,)*7
            self.assertEqual(decode([empty],parse),([empty[:12]],{}))
            with self.assertRaises(ValueError):decode([empty[:-1]+(42,)],parse)
    def test_reject(self):
        r=row('a',1)
        for bad in [r[:-1],r[:-1]+(None,),r[:12]+('EdgeAnchor',)+r[13:],r[:-1]+(43,)]:
            with self.assertRaises(ValueError):decode([r,bad],parse)
    def test_real_template(self):
        from plan_probe import load_sql
        s=load_sql('base-wait')['text'].split(' as vw_order FROM (')[1].split(') r),\n picked AS')[0].replace('$8',':row_limit')
        t=project(s)
        self.assertEqual(t.count('n.version'),2)
        self.assertEqual(t.count("n.props->'access'"),s.count("n.props->'access'"))
        self.assertIsNone(project(s.replace('n.props AS target_props','NULL AS target_props',1)))
        self.assertIsNone(project(s.replace('ord LIMIT','ord DESC LIMIT')))
    def test_visit(self):
        s='WITH RECURSIVE foo AS (...) SELECT * FROM ('+MARK+' FROM reached c JOIN anchors s ON s.id=c.origin_id UNION ALL '+OUT+'0::bigint AS rule_id FROM reached c JOIN anchors s ON s.id=c.origin_id LEFT JOIN LATERAL ('+PATH+' FROM anchors e JOIN anchors n ON n.id=CASE ...) m ON TRUE WHERE guard)'+TAIL
        self.assertIn('WHERE guard',project(s))
        self.assertIsNone(project(s.replace('target_props FROM anchors','target_props ,e.arch_type AS edge_type FROM anchors')))
if __name__=='__main__':unittest.main()
