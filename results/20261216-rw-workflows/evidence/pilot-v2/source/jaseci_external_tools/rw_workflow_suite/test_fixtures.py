import unittest
from uuid import UUID
from fixtures import specification, expected, expected_nodes
class Oracles(unittest.TestCase):
    def mapping(self,spec):return {n['id']:UUID(int=i+1).hex for i,n in enumerate(spec['fixture']['nodes'])}
    def test_jdrive_removes_subtree_paths(self):
        s=specification('jdrive_rw');m=self.mapping(s);e=expected(s,m)
        self.assertEqual(len(s['fixture']['nodes']),255)
        self.assertEqual(len(e['before']),193)
        self.assertLess(len(e['after']),len(e['before']))
        self.assertNotIn(m[s['target_key']],{r['id'] for r in e['after']})
        self.assertEqual(e['after'],sorted(e['after'],key=lambda r:r['path']))
    def test_fga_revoke_retains_sharing_cycle(self):
        s=specification('openfga_rw');m=self.mapping(s);e=expected(s,m)
        self.assertEqual(e['before'],{'allowed':True});self.assertEqual(e['after'],{'allowed':False})
        self.assertTrue({'group:cycle','group:shared'}.issubset(m))
    def test_changes_only_one_field_and_restores(self):
        for app in ('jdrive_rw','openfga_rw'):
            s=specification(app);m=self.mapping(s)
            a=expected_nodes(s,after=False);b=expected_nodes(s,after=True)
            self.assertEqual([key for key in a if a[key]!=b[key]],[s['target_key']])
            reverse=expected(s,m,before=s['after'],after=s['before']);forward=expected(s,m)
            self.assertEqual(reverse['after'],forward['before'])
            self.assertEqual(reverse['before'],forward['after'])
if __name__=='__main__':unittest.main()
