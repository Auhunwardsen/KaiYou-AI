import unittest,tempfile,random,struct
from pathlib import Path
from pilot import *
class Pilot(unittest.TestCase):
 def test_01_roundtrip(self):
  for d in workloads().values():self.assertEqual(decode(tournament(d)[0]),d)
 def test_02_dedup(self):
  b=random.Random(1).randbytes(40000);self.assertLess(len(pack([b,b])),50000)
 def test_03_insert(self):
  b=random.Random(1).randbytes(90000);self.assertLess(len(pack([b,b[:20000]+b'insert'+b[20000:]])),130000)
 def test_04_regression(self):
  for d in workloads().values():
   b,r=tournament(d);self.assertLessEqual(len(b),r[0]['bytes'])
 def test_05_corruption(self):
  b=envelope(0,pack([b'abc']),pack([b'abc']));self.assertRaises(ValueError,decode,b[:-1]+bytes([b[-1]^1]))
 def test_06_cap(self):self.assertRaises(ValueError,tournament,[b'x'*(1024*1024+1)])
 def test_07_apply(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'x';d=[b'abc'*1000];apply(p,d);self.assertEqual(decode(p.read_bytes()),d);old=p.read_bytes();apply(p,d);self.assertEqual(p.read_bytes(),old)
 def test_08_budget(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'x';self.assertRaises(ValueError,apply,p,[b'abc'],1);self.assertFalse(p.exists())
 def test_09_different(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'x';apply(p,[b'a']);old=p.read_bytes();self.assertRaises(ValueError,apply,p,[b'b']);self.assertEqual(p.read_bytes(),old)
 def test_10_malformed(self):
  self.assertRaises(ValueError,unpack,b'\x01\x00\x00\x00');self.assertRaises(ValueError,decode,envelope(99,b'',b''))
