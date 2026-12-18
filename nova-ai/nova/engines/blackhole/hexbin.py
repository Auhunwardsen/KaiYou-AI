"""Single-writer compact snapshot store. No executable updates."""
import bz2, hashlib, struct, zlib, lzma, os, tempfile, re, time, json, urllib.request, urllib.error, argparse
from pathlib import Path
from codec import encode, decode
from density import candidates as extra, base
STAGE=int(os.environ.get("HEXBIN_STAGE","20"))
MAX=1024*1024
MAGIC=b'HXB\x0b'
def vi(n):
    b=bytearray()
    while n>=128:b.append((n&127)|128);n>>=7
    b.append(n);return bytes(b)
def readvi(b,p):
    n=0
    for i in range(10):
        if p>=len(b):raise ValueError('truncated varint')
        x=b[p];p+=1;n|=(x&127)<<(7*i)
        if x<128:return n,p
    raise ValueError('varint')
def field(b):return vi(len(b))+b
def readfield(b,p):
    n,p=readvi(b,p)
    if n>len(b)-p:raise ValueError('truncated field')
    return b[p:p+n],p+n
def sha(b):return hashlib.sha256(b).digest()
def delta(a,b):
    if len(a)!=len(b):return None
    return zlib.compress(bytes(x^y for x,y in zip(a,b)),9)
def serialize(docs,refs,settings,mode,stage=None):
    stage=STAGE if stage is None else stage
    out=bytearray(vi(len(docs))); prev=[]
    for b in docs:
        candidates=[b'\x00'+base(b)]
        if mode>=3 and b:
            for size in range(1,min(256,len(b))+1):
                if len(b)%size==0 and b[:size]*(len(b)//size)==b:
                    candidates.append(b'\x02'+vi(len(b)//size)+b[:size]);break
        if mode>=1:
            for i,a in list(enumerate(prev))[-8:]:
                d=delta(a,b)
                if d is not None:candidates.append(b'\x01'+vi(i)+d)
        candidates.extend(extra(b,prev,stage,vi))
        out+=field(min(candidates,key=len));prev.append(b)
    out+=vi(len(refs))
    for s,i in sorted(refs.items()):out+=field(s.encode())+vi(i)
    out+=field(json.dumps(settings,separators=(',',':'),sort_keys=True).encode())
    raw=bytes(out); candidates=[b'\x00'+raw]
    if mode>=2:candidates.extend([b'\x01'+zlib.compress(raw,9),b'\x02'+lzma.compress(raw,preset=3)])
    if stage>=19: candidates.append(b"\x03"+bz2.compress(raw))
    if stage>=20: candidates.append(b"\x04"+lzma.compress(raw,preset=5))
    payload=min(candidates,key=len)
    return MAGIC+sha(payload)+payload

def parse(blob,cap):
    if blob[:4]!=MAGIC or sha(blob[36:])!=blob[4:36]:raise ValueError('integrity failure')
    if len(blob)<37:raise ValueError('truncated header')
    mode=blob[36]; b=blob[37:]
    if mode==1:
        d=zlib.decompressobj();b=d.decompress(b,cap+1)
        if not d.eof or d.unused_data:raise ValueError('bad stream')
    elif mode==2:
        d=lzma.LZMADecompressor(memlimit=64*1024**2);b=d.decompress(b,max_length=cap+1)
        if not d.eof or d.unused_data:raise ValueError('bad stream')
    elif mode in (3,4):
        d=bz2.BZ2Decompressor() if mode==3 else lzma.LZMADecompressor(memlimit=64*1024**2)
        b=d.decompress(b,max_length=cap+1)
        if not d.eof or d.unused_data:raise ValueError("bad stream")
    elif mode!=0:raise ValueError('mode')
    if len(b)>cap:raise ValueError('manifest limit')
    n,p=readvi(b,0);docs=[];total=0
    for _ in range(n):
        v,p=readfield(b,p)
        if not v:raise ValueError('empty record')
        if v[0]==0:
            if len(v)<6 or struct.unpack('<I',v[2:6])[0]>MAX:raise ValueError('record limit')
            raw=decode(v[1:])
        elif v[0]==1:
            i,q=readvi(v,1);a=docs[i];d=zlib.decompressobj();r=d.decompress(v[q:],len(a)+1)
            if len(r)!=len(a) or not d.eof or d.unused_data:raise ValueError('delta')
            raw=bytes(x^y for x,y in zip(a,r))
        elif v[0]==2:
            count,q=readvi(v,1);unit=v[q:]
            if not unit or count*len(unit)>MAX:raise ValueError('repeat limit')
            raw=unit*count
        elif v[0]==3:
            i,q=readvi(v,1);pfx,q=readvi(v,q);sfx,q=readvi(v,q);a=docs[i]
            if pfx+sfx>len(a) or pfx+sfx+len(v)-q>MAX:raise ValueError('patch limit')
            raw=a[:pfx]+v[q:]+(a[-sfx:] if sfx else b'')
        elif v[0]==4:
            i,q=readvi(v,1);size,q=readvi(v,q)
            if size>MAX:raise ValueError('dictionary limit')
            d=zlib.decompressobj(zdict=docs[i][-32768:]);raw=d.decompress(v[q:],size+1)
            if len(raw)!=size or not d.eof or d.unused_data:raise ValueError('dictionary stream')
        else:raise ValueError('codec')
        total+=len(raw)
        if total>cap:raise ValueError('logical memory limit')
        docs.append(raw)
    n,p=readvi(b,p);refs={}
    for _ in range(n):
        s,p=readfield(b,p);i,p=readvi(b,p)
        if i>=len(docs):raise ValueError('reference')
        refs[s.decode()]=i
    s,p=readfield(b,p)
    if p!=len(b):raise ValueError('trailing data')
    return docs,refs,json.loads(s)

class Memory:
    def __init__(self,path='memory.hxb',budget=64*1024**2,logical_limit=128*1024**2,mode=3):
        self.path=Path(path);self.budget=budget;self.cap=logical_limit;self.mode=mode
        self.docs,self.refs,self.settings=([],{}, {})
        if self.path.exists():
            if self.path.stat().st_size>budget:raise ValueError('budget')
            self.docs,self.refs,self.settings=parse(self.path.read_bytes(),self.cap)
    def commit(self,docs,refs,settings,only_smaller=False):
        if sum(map(len,docs))>self.cap:raise ValueError('logical limit')
        blob=min((serialize(docs,refs,settings,self.mode,stage) for stage in range(12,STAGE+1)),key=len)
        if len(blob)>self.budget:raise ValueError('storage budget')
        if parse(blob,self.cap)!=(docs,refs,settings):raise ValueError('verification')
        old=self.path.stat().st_size if self.path.exists() else 0
        if only_smaller and old and len(blob)>=old:return 0
        fd,tmp=tempfile.mkstemp(dir=self.path.parent,prefix='.hxb-')
        try:
            with os.fdopen(fd,'wb') as f:f.write(blob);f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.path)
            if os.name=='posix':
                fd=os.open(self.path.parent,os.O_RDONLY)
                try:os.fsync(fd)
                finally:os.close(fd)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
        self.docs,self.refs,self.settings=docs,refs,settings
        return max(0,old-len(blob))
    def remember(self,text,source='manual'):
        b=text.encode() if isinstance(text,str) else bytes(text)
        if len(b)>MAX or len(source.encode())>2048:raise ValueError('record limit')
        docs=self.docs.copy();refs=self.refs.copy()
        if b not in docs:docs.append(b)
        if source in refs and refs[source]!=docs.index(b):
            refs[source+'#sha256='+sha(docs[refs[source]]).hex()]=refs[source]
        refs[source]=docs.index(b)
        if docs!=self.docs or refs!=self.refs:self.commit(docs,refs,self.settings)
        return sha(b).hex()
    def get(self,key):
        for b in self.docs:
            if sha(b).hex()==key:return b
        raise KeyError(key)
    def recall(self,query,limit=5):
        terms=set(re.findall(r'\w+',query.lower()));hits=[]
        for i,b in enumerate(self.docs):
            text=b.decode('utf8','replace');score=len(terms&set(re.findall(r'\w+',text.lower())))
            if score:
                match=re.search(r'\b(?:'+'|'.join(map(re.escape,terms))+r')\b',text,re.I);start=max(0,match.start()-100) if match else 0
                hits.append(dict(id=sha(b).hex(),score=score,text=text[start:start+2000],sources=[s for s,j in self.refs.items() if j==i]))
        return sorted(hits,key=lambda x:-x['score'])[:max(0,limit)]
    def optimize(self):return self.commit(self.docs,self.refs,self.settings,True)
    def stats(self):return dict(database_bytes=self.path.stat().st_size if self.path.exists() else 0,logical_bytes=sum(map(len,self.docs)),records=len(self.docs))
    def close(self):pass
    def reserve(self,n,cap):
        day=str(int(time.time()//86400));used=self.settings.get('used',0) if self.settings.get('day')==day else 0
        if n<0 or used+n>cap:return False
        self.commit(self.docs,self.refs,dict(self.settings,day=day,used=used+n));return True

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None
class Learner:
    def __init__(self,memory,urls,mbps=800,daily_bytes=50_000_000):
        from urllib.parse import urlsplit
        self.m=memory;self.urls=tuple(urls);self.rate=mbps*1e6/800;self.cap=daily_bytes
        if not 0<self.rate or daily_bytes<=0:raise ValueError('limits')
        for u in urls:
            p=urlsplit(u)
            if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443):raise ValueError('HTTPS only')
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def fetch(self,url):
        if url not in self.urls:raise ValueError('not approved')
        # Reserve worst-case body before opening connection; conservative accounting.
        if not self.m.reserve(MAX+1,self.cap):raise ValueError('daily budget')
        headers={'Accept-Encoding':'identity','User-Agent':'HexBinResearch/12'}
        validators=self.m.settings.get('validators',{}).get(url,{})
        headers.update(validators)
        try:r=self.opener.open(urllib.request.Request(url,headers=headers),timeout=15)
        except urllib.error.HTTPError as e:
            if e.code==304:e.close();return 'unchanged'
            e.close();raise
        with r:
            if r.headers.get('Content-Encoding','identity')!='identity' or r.headers.get_content_type() not in ('text/plain','text/html','application/json','application/xml','text/xml'):raise ValueError('unsupported content')
            b=bytearray()
            while len(b)<=MAX:
                n=min(8192,MAX+1-len(b));time.sleep(n/self.rate);v=r.read(n)
                if not v:
                    key=self.m.remember(b,url)
                    validators=dict(self.m.settings.get('validators',{}));validators[url]={k:r.headers[h] for k,h in [('If-None-Match','ETag'),('If-Modified-Since','Last-Modified')] if r.headers.get(h)}
                    self.m.commit(self.m.docs,self.m.refs,dict(self.m.settings,validators=validators))
                    return key
                b.extend(v)
            raise ValueError('record limit')
    def cycle(self):
        for u in self.urls:
            try:print(u,self.fetch(u),flush=True)
            except Exception as e:print(u,type(e).__name__,str(e),flush=True)
        self.m.optimize()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['learn','stats','optimize']);p.add_argument('--config',default='config.json');p.add_argument('--db',default='memory.hxb');p.add_argument('--once',action='store_true');a=p.parse_args();c=json.loads(Path(a.config).read_text());m=Memory(a.db,c['storage_mb']*1024**2,c['logical_mb']*1024**2)
    if a.mode=='stats':print(m.stats())
    elif a.mode=='optimize':print(m.optimize())
    else:
        l=Learner(m,c['urls'],c['network_mbps'],c['daily_bytes'])
        while True:
            l.cycle()
            if a.once:break
            time.sleep(max(60,c['interval_seconds']))
