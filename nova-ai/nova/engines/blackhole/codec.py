"""Experimental lossless codecs for HexBin. Compare full encoded payloads."""
import struct, zlib, bz2, lzma, math
from collections import Counter

def pack(values,bits):
    out=bytearray(); a=n=0
    for v in values:
        a|=v<<n; n+=bits
        while n>=8: out.append(a&255); a>>=8; n-=8
    if n: out.append(a)
    return bytes(out)

def unpack(data,bits,count):
    if bits==0: return [0]*count
    if len(data)!=(bits*count+7)//8: raise ValueError('bad packed length')
    a=n=i=0; out=[]
    for _ in range(count):
        while n<bits: a|=data[i]<<n; i+=1; n+=8
        out.append(a&((1<<bits)-1)); a>>=bits; n-=bits
    return out

def encode(data):
    options=[(0,data),(1,zlib.compress(data,9)),(2,bz2.compress(data)),(3,lzma.compress(data,preset=3))]
    if data:
        alphabet=sorted(set(data)); bits=(len(alphabet)-1).bit_length(); lookup={v:i for i,v in enumerate(alphabet)}
        options.append((4,bytes([len(alphabet)-1])+bytes(alphabet)+pack((lookup[v] for v in data),bits)))
    if len(data)>=12 and len(data)%4==0:
        v=list(x[0] for x in struct.iter_unpack('<I',data)); mask=0xffffffff
        lo=min(v); bits=(max(v)-lo).bit_length()
        options.append((5,struct.pack('<IB',lo,bits)+pack((x-lo for x in v),bits)))
        step=(v[1]-v[0])&mask
        residual=[(x-v[0]-i*step)&mask for i,x in enumerate(v)]
        if not any(residual): options.append((6,struct.pack('<II',v[0],step)))
        else:
            raw=struct.pack('<'+'I'*len(v),*residual)
            options.append((7,struct.pack('<II',v[0],step)+zlib.compress(raw,9)))
        # Predict using the modal first difference; sparse deviations become residuals.
        step=Counter((b-a)&mask for a,b in zip(v,v[1:])).most_common(1)[0][0]
        raw=b''.join(struct.pack('<I',(b-a-step)&mask) for a,b in zip(v,v[1:]))
        options.append((8,struct.pack('<II',v[0],step)+zlib.compress(raw,9)))
    c,p=min(options,key=lambda x:len(x[1])); return struct.pack('<BI',c,len(data))+p

def decode(blob):
    c,n=struct.unpack('<BI',blob[:5]); p=blob[5:]
    if n>16*1024*1024: raise ValueError('size limit')
    def inflate(p,size):
        d=zlib.decompressobj(); b=d.decompress(p,size+1)
        if len(b)!=size or not d.eof or d.unused_data: raise ValueError('bad stream')
        return b
    if c==0: b=p
    elif c==1: b=inflate(p,n)
    elif c in (2,3):
        d=bz2.BZ2Decompressor() if c==2 else lzma.LZMADecompressor(memlimit=64*1024*1024); b=d.decompress(p,max_length=n+1)
        if not d.eof or d.unused_data: raise ValueError('bad stream')
    elif c==4:
        k=p[0]+1; a=p[1:1+k]; b=bytes(a[i] for i in unpack(p[1+k:],(k-1).bit_length(),n))
    elif c==5:
        lo,bits=struct.unpack('<IB',p[:5]); b=b''.join(struct.pack('<I',lo+x) for x in unpack(p[5:],bits,n//4))
    elif c in (6,7,8):
        a,s=struct.unpack('<II',p[:8]); mask=0xffffffff
        if c==6: vals=((a+i*s)&mask for i in range(n//4))
        elif c==7: vals=((a+i*s+r[0])&mask for i,r in enumerate(struct.iter_unpack('<I',inflate(p[8:],n))))
        else:
            v=[a]
            for (r,) in struct.iter_unpack('<I',inflate(p[8:],n-4)): v.append((v[-1]+s+r)&mask)
            vals=v
        b=b''.join(struct.pack('<I',x) for x in vals)
    else: raise ValueError('unknown codec')
    if len(b)!=n: raise ValueError('size mismatch')
    return b
