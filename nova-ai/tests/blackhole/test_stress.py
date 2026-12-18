import unittest,random,struct,zlib,lzma,tempfile
from pathlib import Path
import pilot,codec,hexbin
class Stress(unittest.TestCase): pass
def case(g,i):
 def test(self):
  r=random.Random(i+1000*g); n=r.randrange(2048); b=r.randbytes(n)
  if g==0: self.assertEqual(codec.decode(codec.encode(b)),b)
  elif g==1:
   b=bytes(r.randrange(1+i%16) for _ in range(n));self.assertEqual(codec.decode(codec.encode(b)),b)
  elif g==2:
   a=r.getrandbits(32);s=r.getrandbits(32);b=b''.join(struct.pack('<I',(a+j*s)&0xffffffff) for j in range(i+3));self.assertEqual(codec.decode(codec.encode(b)),b)
  elif g==3:
   docs=[b,b,b[:n//2]+b'x'+b[n//2:],b''];self.assertEqual(pilot.unpack(pilot.pack(docs)),docs)
  elif g==4:
   raw=pilot.pack([b]);tag=i%4
   if tag==2 and pilot.Z is None:tag=1
   p=[lambda:raw,lambda:zlib.compress(raw),lambda:pilot.zstd(raw),lambda:lzma.compress(raw)][tag]();self.assertEqual(pilot.decode(pilot.envelope(tag,raw,p)),[b])
  elif g==5:
   raw=pilot.pack([b]);blob=bytearray(pilot.envelope(0,raw,raw));blob[r.randrange(len(blob))]^=1;self.assertRaises(ValueError,pilot.decode,bytes(blob))
  elif g==6:
   raw=pilot.pack([b]);self.assertRaises(ValueError,pilot.unpack,raw[:r.randrange(len(raw))])
  elif g==7:
   docs=[b,b[:n//2]+b'x'+b[n//2:]];blob,rows=pilot.tournament(docs);self.assertEqual(pilot.decode(blob),docs);self.assertEqual(len(blob),min(x['bytes'] for x in rows))
  elif g==8:
   raw=bytes([1,i%128]);blob=hexbin.MAGIC+hexbin.sha(b'\0'+raw)+b'\0'+raw;self.assertRaises(ValueError,pilot.decode,blob)
  elif g==9:
   with tempfile.TemporaryDirectory() as d:
    p=Path(d)/'a';docs=[b];pilot.apply(p,docs);old=p.read_bytes();pilot.apply(p,docs);self.assertEqual(p.read_bytes(),old);self.assertRaises(ValueError,pilot.apply,p,[b+b'x']);self.assertEqual(p.read_bytes(),old)
 return test
for g in range(10):
 for i in range(98):setattr(Stress,f'test_{g:02}_{i:03}',case(g,i))
