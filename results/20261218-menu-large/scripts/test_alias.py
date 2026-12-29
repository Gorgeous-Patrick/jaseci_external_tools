import unittest
from measure import U
from menu_alias_observer import bind_alias

def k(*origins):
    return ('pairs',1,'SQL',(('actor','viewer'),('origin',origins)))
def source(x,rows):
    return ((rows,()),dict(canonical=k(x),validity=42,copies=[x+str(i)for i,_ in enumerate(rows)],identities=rows))

class TestAlias(unittest.TestCase):
    def setUp(self):
        self.a=(('target','edge1'),('target','edge2'))
        self.b=(('other','edge3'),)
        self.all=(self.a+self.b,())
        self.ones={k('a'):source('a',self.a),k('b'):source('b',self.b),k('c'):source('c',())}
    def test_combined(self):
        self.assertEqual(bind_alias(k('a','c','b'),self.all,self.ones,42)['copies'],['a0','a1','b0'])
    def test_order(self):
        with self.assertRaises(ValueError):bind_alias(k('b','a'),self.all,self.ones,42)
    def test_incomplete(self):
        with self.assertRaises(KeyError):bind_alias(k('a','z','b'),self.all,self.ones,42)
    def test_different_sql(self):
        with self.assertRaises(KeyError):bind_alias(('pairs',1,'other',k('a','b')[3]),self.all,self.ones,42)
    def test_epoch(self):
        with self.assertRaises(ValueError):bind_alias(k('a','b'),self.all,self.ones,41)
    def test_truncated(self):
        with self.assertRaises(ValueError):bind_alias(k('a','b'),(self.a,()),self.ones,42)
    def test_residual(self):
        with self.assertRaises(ValueError):bind_alias(k('a','b'),(self.all[0],('filter',)),self.ones,42)
if __name__=='__main__':unittest.main()
