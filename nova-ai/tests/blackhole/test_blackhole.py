import unittest, random, tempfile, sqlite3, math
from blackhole import Blackhole, relevance, valid_trial, compile_self
from pathlib import Path
class BlackholeTests(unittest.TestCase):
    def test_build(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'app.pyz';self.assertEqual(len(compile_self(p)),64);self.assertTrue(p.exists())
    def test_promotion(self):
        g=Blackhole.__new__(Blackhole);g.state=sqlite3.connect(':memory:');g.state.execute('CREATE TABLE recipes(skill,version,recipe,score,bytes,seconds,PRIMARY KEY(skill,version))')
        self.assertTrue(g.promote('a','1',{},1,100,2));self.assertFalse(g.promote('a','1',{},1,101,1));self.assertTrue(g.promote('a','1',{},1,99,3));self.assertFalse(g.promote('a','1',{},.9,1,1));g.close()
def case(i):
    def test(self):
        r=random.Random(i); n=r.randrange(1,10000); mode=i%5
        if mode==0:self.assertEqual(relevance(f'word{n}',f'WORD{n} extra'),1)
        elif mode==1:self.assertEqual(relevance(f'word{n}',f'other{n}'),0)
        elif mode==2:self.assertFalse(valid_trial(1,-n,1))
        elif mode==3:self.assertFalse(valid_trial(float('nan'),n,1))
        else:self.assertTrue(valid_trial(1,n,r.random()))
    return test
for i in range(1271):setattr(BlackholeTests,f'test_generated_{i:04}',case(i))
