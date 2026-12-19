import unittest,tempfile,io,random
from pathlib import Path
from autonomous import Memory,decode_block
class AutonomousTests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name);self.inbox=self.root/'inbox';self.inbox.mkdir();self.m=Memory(self.root/'db')
 def tearDown(self):self.m.close();self.t.cleanup()
 def test_repeat(self):
  p=self.inbox/'motor.py';p.write_text('PWM duty cycle');self.assertEqual(len(self.m.cycle(self.inbox)['imports']),1);self.assertEqual(self.m.cycle(self.inbox)['imports'],[]);self.assertTrue(self.m.recall('PWM')['evidence'])
 def test_versions(self):
  p=self.inbox/'x.txt';p.write_text('first');a=self.m.absorb(p);p.write_text('second');b=self.m.absorb(p);self.assertNotEqual(a,b);self.assertEqual(self.m.stats()['files'],2)
 def test_protected(self):
  i=self.m.add('x',io.BytesIO(b'x'));self.assertRaises(ValueError,self.m.restore,i,self.root/'db')
 def test_corrupt(self):
  self.m.add('x',io.BytesIO(b'x'));self.m.db.execute("UPDATE blocks SET data=x'00'");self.m.db.commit();self.assertRaises(ValueError,self.m.optimize)
 def test_restart(self):
  p=self.inbox/'x.txt';p.write_text('hello');self.m.absorb(p);self.m.close();self.m=Memory(self.root/'db');self.assertIsNone(self.m.absorb(p))
 def test_unknown_codec(self):self.assertRaises(ValueError,decode_block,99,b'x')
def case(i):
 def test(self):
  r=random.Random(i);b=(r.randbytes(i+1)*30) if i%2 else r.randbytes(i*20);ident=self.m.add('x',io.BytesIO(b));before=self.m.stats();self.m.optimize();self.m.restore(ident,self.root/'out');self.assertEqual((self.root/'out').read_bytes(),b);self.assertLessEqual(self.m.usage(),before['database_bytes'])
 return test
for i in range(100):setattr(AutonomousTests,f'test_optimize_{i:03}',case(i))
