import unittest,tempfile,io,zipfile,random
from pathlib import Path
from media import Store,CHUNK
class MediaTests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.p=Path(self.t.name);self.m=Store(self.p/'db')
 def tearDown(self):self.m.close();self.t.cleanup()
 def test_search(self):
  i=self.m.add('motor.py',io.BytesIO(b'PWM duty cycle'));self.assertEqual(self.m.find('PWM')[0]['id'],i)
 def test_annotation(self):
  i=self.m.add('clip.mp4',io.BytesIO(b'fake'));self.m.annotate(i,'00:03 motor');self.assertEqual(self.m.find('motor')[0]['id'],i)
 def test_dedup(self):
  b=b'x'*CHUNK;self.m.add('a',io.BytesIO(b));self.m.add('b',io.BytesIO(b));self.assertEqual(self.m.stats()['unique_blocks'],1)
 def test_zip(self):
  p=self.p/'a.zip'
  with zipfile.ZipFile(p,'w') as z:z.writestr('a.py','hello motor')
  self.m.import_zip(p);self.assertEqual(len(self.m.find('motor')),1)
 def test_traversal(self):
  p=self.p/'a.zip'
  with zipfile.ZipFile(p,'w') as z:z.writestr('../evil','x')
  with self.assertRaises(ValueError):self.m.import_zip(p)
 def test_budget(self):
  self.m.budget=self.m.usage();self.assertRaises(ValueError,self.m.add,'x',io.BytesIO(random.Random(1).randbytes(CHUNK)));self.assertEqual(self.m.stats()['files'],0)
 def test_corruption(self):
  i=self.m.add('x',io.BytesIO(b'hello'));self.m.db.execute("UPDATE blocks SET data=x'00'");self.m.db.commit();out=self.p/'out';out.write_bytes(b'old');self.assertRaises(ValueError,self.m.restore,i,out);self.assertEqual(out.read_bytes(),b'old')
 def test_duplicate_name(self):
  self.m.add('x',io.BytesIO(b'a'));self.assertRaises(ValueError,self.m.add,'x',io.BytesIO(b'b'))
 def test_limit(self):self.assertRaises(ValueError,self.m.add,'x',io.BytesIO(b'123'),2)
 def test_restart(self):
  i=self.m.add('x',io.BytesIO(b'abc'));self.m.close();self.m=Store(self.p/'db');self.m.restore(i,self.p/'out');self.assertEqual((self.p/'out').read_bytes(),b'abc')
def generated(i):
 def test(self):
  b=random.Random(i).randbytes(i*17);ident=self.m.add('asset'+str(i)+['.jpg','.mp4','.py','.bin'][i%4],io.BytesIO(b));self.m.restore(ident,self.p/'out');self.assertEqual((self.p/'out').read_bytes(),b)
 return test
for i in range(100):setattr(MediaTests,f'test_roundtrip_{i:03}',generated(i))
