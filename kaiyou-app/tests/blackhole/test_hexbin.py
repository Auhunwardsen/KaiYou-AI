import unittest,tempfile,random,struct
from pathlib import Path
from hexbin import Memory,Learner,sha
class Tests(unittest.TestCase):
 def setUp(self):self.t=tempfile.TemporaryDirectory();self.p=Path(self.t.name)/'m';self.m=Memory(self.p)
 def tearDown(self):self.t.cleanup()
 def test_01_roundtrip(self):
  for i,b in enumerate([b'',b'a'*10000,bytes(range(256)),random.Random(2).randbytes(10000)]):self.assertEqual(self.m.get(self.m.remember(b,str(i))),b)
 def test_02_duplicate(self):
  self.m.remember('hello','a');self.m.remember('hello','b');self.assertEqual(len(self.m.docs),1)
 def test_03_restart(self):
  k=self.m.remember('hello','a');self.assertEqual(Memory(self.p).get(k),b'hello')
 def test_04_sequence(self):
  b=struct.pack('<50000I',*range(50000));self.m.remember(b);self.assertLess(self.p.stat().st_size,256)
 def test_05_delta(self):
  r=random.Random(1);b=r.randbytes(50000)
  for i in range(4):self.m.remember(b[:100]+r.randbytes(20)+b[120:],str(i))
  self.assertLess(self.p.stat().st_size,55000)
  for i in range(2):
   d=b[:100]+b"inserted"* (i+1)+b[100:];self.assertEqual(self.m.get(self.m.remember(d,"insert"+str(i))),d)
  if __import__("hexbin").STAGE>=16:self.assertLess(self.p.stat().st_size,56000)
 def test_06_corruption(self):
  self.m.remember('hello');b=self.p.read_bytes();self.p.write_bytes(b[:-1]+bytes([b[-1]^1]));self.assertRaises(ValueError,Memory,self.p)
 def test_07_budget(self):
  self.m.remember('hello');old=self.p.read_bytes();self.m.budget=len(old);self.assertRaises(ValueError,self.m.remember,random.Random(2).randbytes(1000));self.assertEqual(self.p.read_bytes(),old)
 def test_08_search_history(self):
  k=self.m.remember('PWM motor','a');self.m.remember('new motor','a');self.assertEqual(self.m.get(k),b'PWM motor');self.assertEqual(len(self.m.recall('motor')),2)
 def test_09_network(self):
  self.assertTrue(self.m.reserve(5,10));self.assertFalse(Memory(self.p).reserve(6,10));self.assertRaises(ValueError,Learner,self.m,['http://example.com']);self.assertRaises(ValueError,Learner(self.m,[]).fetch,'https://example.com')
 def test_10_optimization(self):
  self.m.mode=0;self.m.remember('hello'*1000,'a');old=self.p.stat().st_size;self.m.mode=2;self.m.optimize();self.assertLessEqual(self.p.stat().st_size,old);self.assertEqual(self.m.get(sha(b'hello'*1000).hex()),b'hello'*1000)
if __name__=='__main__':unittest.main()
