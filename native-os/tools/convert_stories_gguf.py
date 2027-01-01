"""Convert pinned llama2.c Stories260K to bounded Llama-shaped GGUF v3 fixtures.
Reference scalar quantizer: per-32 FP16 scale, GGML Q4_0 and Q8_0.
Retain matrices with non-block-aligned rows and normalization as F32.
The original tokenizer is supplied separately to the native smoke decoder.
"""
import math
import struct
import sys
from pathlib import Path

def pack(fmt, *v): return struct.pack("<" + fmt, *v)
def string(s):
    b=s.encode() if isinstance(s,str) else s
    return pack("Q",len(b))+b

def quant_block(values,kind):
    if len(values)!=32 or not all(math.isfinite(x) for x in values):
        raise ValueError("invalid input block")
    if kind==2:
        maximum=max(values,key=abs)
        d=maximum/-8
        scale=pack("e",d)
        q=[max(0,min(15,int(x/d+8.5))) if d else 8 for x in values]
        return scale+bytes(q[i]|q[i+16]<<4 for i in range(16))
    if kind==8:
        d=max(map(abs,values))/127
        scale=pack("e",d)
        q=[max(-127,min(127,int(x/d+(0.5 if x>=0 else -0.5)))) if d else 0 for x in values]
        return scale+pack("32b",*q)
    raise ValueError("unsupported quant type")

def write_model(source,target,kind):
    raw=Path(source).read_bytes()
    d,h,l,heads,kv,vocab,seq=struct.unpack_from("<7i",raw)
    assert (d,l,heads,kv,abs(vocab),seq)==(64,5,8,4,512,512)
    pos=28
    tensors=[]
    def take(name,cols,rows,quant=True):
        nonlocal pos
        size=cols*rows*4
        data=raw[pos:pos+size]
        if len(data)!=size: raise ValueError("truncated")
        pos+=size
        ty=kind if quant and cols%32==0 and rows>1 else 0
        if ty:
            values=struct.unpack("<"+"f"*(cols*rows),data)
            data=b"".join(quant_block(values[i:i+32],ty) for i in range(0,len(values),32))
        tensors.append((name,(cols,rows) if rows>1 else (cols,),ty,data))
    take("token_embd.weight",d,abs(vocab))
    for suffix,cols,rows in [("attn_norm.weight",d,1),("attn_q.weight",d,d),("attn_k.weight",d,d*kv//heads),
        ("attn_v.weight",d,d*kv//heads),("attn_output.weight",d,d),("ffn_norm.weight",d,1),
        ("ffn_gate.weight",d,h),("ffn_down.weight",h,d),("ffn_up.weight",d,h)]:
        for i in range(l):take(f"blk.{i}.{suffix}",cols,rows)
    take("output_norm.weight",d,1)
    pos+=seq*(d//heads)*4
    if vocab>0:
        _,dims,ty,data=tensors[0];tensors.append(("output.weight",dims,ty,data))
    else:take("output.weight",d,abs(vocab))
    if pos!=len(raw):raise ValueError("unexpected checkpoint size")
    meta=[("general.architecture",8,string("llama")),("general.alignment",4,pack("I",32))]
    for key,value in [("embedding_length",d),("block_count",l),("attention.head_count",heads),("attention.head_count_kv",kv),("feed_forward_length",h),("context_length",seq)]:
        meta.append(("llama."+key,4,pack("I",value)))
    out=bytearray(b"GGUF"+pack("IQQ",3,len(tensors),len(meta)))
    for key,ty,value in meta:out+=string(key)+pack("I",ty)+value
    payload=bytearray()
    for name,dims,ty,data in tensors:
        payload+=b"\0"*((-len(payload))%32)
        out+=string(name)+pack("I",len(dims))+pack("Q"*len(dims),*dims)+pack("IQ",ty,len(payload))
        payload+=data
    out+=b"\0"*((-len(out))%32)
    out+=payload
    Path(target).write_bytes(out)

if __name__=="__main__":
    src=Path(sys.argv[1])
    for name,kind in [("q4_0",2),("q8_0",8)]:write_model(src,src.with_name(name+".gguf"),kind)
