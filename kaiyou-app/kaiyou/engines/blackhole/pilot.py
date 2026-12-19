"""Offline candidate tournament; trusted built-in codecs only."""
import hashlib, struct, zlib, lzma, ctypes as C, ctypes.util, time, os, tempfile, json, random
from pathlib import Path
from hexbin import serialize, parse
CAP=16*1024*1024
MAGIC=b'HXP1'
Z=None
try:
 Z=C.CDLL(ctypes.util.find_library('zstd'))
 for name,args in [('ZSTD_compressBound',[C.c_size_t]),('ZSTD_compress',[C.c_void_p,C.c_size_t,C.c_char_p,C.c_size_t,C.c_int]),('ZSTD_decompress',[C.c_void_p,C.c_size_t,C.c_char_p,C.c_size_t]),('ZSTD_isError',[C.c_size_t])]:
  f=getattr(Z,name);f.argtypes=args;f.restype=C.c_size_t
except (OSError,AttributeError,TypeError): Z=None

def zstd(b,level=9,decode_size=None):
 if Z is None: raise ValueError('zstd unavailable')
 n=Z.ZSTD_compressBound(len(b)) if decode_size is None else decode_size
 out=C.create_string_buffer(max(1,n))
 r=Z.ZSTD_compress(out,n,b,len(b),level) if decode_size is None else Z.ZSTD_decompress(out,n,b,len(b))
 if Z.ZSTD_isError(r) or (decode_size is not None and r!=n):raise ValueError('zstd error')
 return out.raw[:r]

def chunks(b):
 start=h=0
 for i,x in enumerate(b):
  h=((h<<1)+GEAR[x])&0xffffffff
  if i+1-start>=2048 and ((h&4095)==0 or i+1-start>=16384):
   yield b[start:i+1];start=i+1;h=0
 if start<len(b):yield b[start:]
GEAR=[random.Random(i).getrandbits(32) for i in range(256)]
def pack(docs):
 pool=[];index={};refs=[]
 for b in docs:
  row=[]
  for c in chunks(b):
   if c not in index:index[c]=len(pool);pool.append(c)
   row.append(index[c])
  refs.append(row)
 u=lambda x:struct.pack('<I',x)
 return u(len(pool))+b''.join(u(len(c))+c for c in pool)+u(len(refs))+b''.join(u(len(r))+b''.join(u(i) for i in r) for r in refs)
def unpack(b):
 p=0;total=0
 def u():
  nonlocal p
  if p+4>len(b):raise ValueError('truncated')
  x=struct.unpack_from('<I',b,p)[0];p+=4;return x
 pool=[]
 for _ in range(u()):
  n=u()
  if n>16384 or p+n>len(b):raise ValueError('chunk')
  pool.append(b[p:p+n]);p+=n
 docs=[]
 for _ in range(u()):
  parts=[]
  for _ in range(u()):
   i=u()
   if i>=len(pool):raise ValueError('ref')
   total+=len(pool[i])
   if total>CAP:raise ValueError('logical cap')
   parts.append(pool[i])
  docs.append(b''.join(parts))
 if p!=len(b):raise ValueError('trailing')
 return docs

def envelope(tag,raw,payload):
 header=MAGIC+bytes([tag])+struct.pack('<I',len(raw));return header+hashlib.sha256(header+payload).digest()+payload

def decode(blob):
 if blob.startswith(b'HXB'):return parse(blob,CAP)[0]
 if len(blob)<41 or blob[:4]!=MAGIC or hashlib.sha256(blob[:9]+blob[41:]).digest()!=blob[9:41]:raise ValueError('integrity')
 tag=blob[4];n=struct.unpack_from('<I',blob,5)[0];p=blob[41:]
 if n>CAP:raise ValueError('cap')
 if tag==0:raw=p
 elif tag==1:
  d=zlib.decompressobj();raw=d.decompress(p,n+1)
  if not d.eof or d.unused_data:raise ValueError('stream')
 elif tag==2:raw=zstd(p,decode_size=n)
 elif tag==3:
  d=lzma.LZMADecompressor(memlimit=64*1024**2);raw=d.decompress(p,max_length=n+1)
  if not d.eof or d.unused_data:raise ValueError('stream')
 else:raise ValueError('codec')
 if len(raw)!=n:raise ValueError('size')
 return unpack(raw)

def tournament(docs):
 if sum(map(len,docs))>CAP or any(len(x)>1024*1024 for x in docs):raise ValueError('input cap')
 raw=pack(docs);results=[];best=None
 candidates=[('v20',lambda:serialize(docs,{}, {},3,20)),('cdc-raw',lambda:envelope(0,raw,raw)),('cdc-deflate',lambda:envelope(1,raw,zlib.compress(raw,9))),('cdc-xz',lambda:envelope(3,raw,lzma.compress(raw,preset=3)))]
 if Z is not None:candidates.extend((f'cdc-zstd-{i}',lambda i=i:envelope(2,raw,zstd(raw,i))) for i in (3,9,19))
 for name,fn in candidates:
  t=time.perf_counter();blob=fn();enc=time.perf_counter()-t;t=time.perf_counter();ok=decode(blob)==docs;dec=time.perf_counter()-t
  if not ok:raise ValueError('roundtrip '+name)
  results.append(dict(codec=name,bytes=len(blob),encode_s=enc,decode_s=dec))
  if best is None or len(blob)<len(best):best=blob
 return best,results

def apply(path,docs,budget=CAP):
 path=Path(path);blob,results=tournament(docs)
 if path.exists():
  old=path.read_bytes()
  if decode(old)!=docs:raise ValueError('different dataset')
  if len(old)<=len(blob) and len(old)<=budget:return results
 if len(blob)>budget:raise ValueError('budget')
 fd,tmp=tempfile.mkstemp(dir=path.parent)
 try:
  with os.fdopen(fd,'wb') as f:f.write(blob);f.flush();os.fsync(f.fileno())
  if decode(Path(tmp).read_bytes())!=docs:raise ValueError('verification')
  os.replace(tmp,path)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
 return results

def workloads():
 r=random.Random(42);b=r.randbytes(90000)
 return {'repeated':[b'knowledge memory motor control\n'*4000]*3,'versions':[b,b[:20000]+b'inserted data'*200+b[20000:],b[:50000]+r.randbytes(100)+b[50100:]],'sequence':[struct.pack('<30000I',*range(30000))],'random':[r.randbytes(120000)],'code':[Path(__file__).read_bytes(),Path(__file__).with_name('hexbin.py').read_bytes()],'mixed':[b'hello'*1000,b,r.randbytes(5000),b'']}
if __name__=='__main__':
 report={}
 for name,docs in workloads().items():
  best,rows=tournament(docs);report[name]={'logical_bytes':sum(map(len,docs)),'selected_bytes':len(best),'candidates':rows}
 print(json.dumps(report,indent=2))
