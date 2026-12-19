"""Additional snapshot candidates; all retain the V12 container format."""
import zlib,lzma,bz2,struct,os
from functools import lru_cache
import codec
@lru_cache(maxsize=16)
def base(b): return codec.encode(b)
def candidates(b,prev,stage,vi):
    out=[]
    if stage>=13: # variable-length raw record via repeat representation for single byte
        if b and b.count(b[:1])==len(b):out.append(b'\x02'+vi(len(b))+b[:1])
    if stage>=14 and b:
        # compact periodic records, including periods beyond V12's 256 bytes
        p=(b+b).find(b,1,-1)
        if 0<p<len(b) and len(b)%p==0:out.append(b'\x02'+vi(len(b)//p)+b[:p])
    if stage>=15:
        for i,a in enumerate(prev[:-8]):
            if len(a)==len(b):out.append(b'\x01'+vi(i)+zlib.compress(bytes(x^y for x,y in zip(a,b)),9))
    if stage>=16:
        # insertion/deletion patch: common prefix and suffix, literal middle
        for i,a in list(enumerate(prev))[-8:]:
            p=0; n=min(len(a),len(b))
            while p<n and a[p]==b[p]:p+=1
            s=0
            while s<n-p and a[-1-s]==b[-1-s]:s+=1
            if p+s:out.append(b'\x03'+vi(i)+vi(p)+vi(s)+b[p:len(b)-s])
    if stage>=17:
        for i,a in list(enumerate(prev))[-8:]:
            if a and b:
                c=zlib.compressobj(9,zdict=a[-32768:]);out.append(b'\x04'+vi(i)+vi(len(b))+c.compress(b)+c.flush())
    if stage>=18:
        for level in (4,5):out.append(b'\x00'+struct.pack('<BI',3,len(b))+lzma.compress(b,preset=level)) if len(b)<65536 else None
    return out
