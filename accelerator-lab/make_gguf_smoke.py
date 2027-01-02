"""Build a tiny untrained GGUF Llama exclusively for native runtime smoke tests."""
import random
import struct
from pathlib import Path
import sys

def pack(fmt,*args): return struct.pack("<"+fmt,*args)
def string(s):
    b=s.encode()
    return pack("Q",len(b))+b

def build(path):
    vocab=["<unk>","<s>","</s>"]+[f"<0x{i:02X}>" for i in range(256)]+["?"]
    meta={
      "general.architecture":(8,"llama"),"general.name":(8,"OptyCore untrained smoke fixture"),
      "general.file_type":(4,0),"llama.context_length":(4,128),
      "llama.embedding_length":(4,32),"llama.block_count":(4,2),
      "llama.feed_forward_length":(4,64),"llama.attention.head_count":(4,4),
      "llama.attention.head_count_kv":(4,2),"llama.attention.layer_norm_rms_epsilon":(6,1e-5),
      "llama.rope.dimension_count":(4,8),"tokenizer.ggml.model":(8,"llama"),
      "tokenizer.ggml.tokens":(9,(8,vocab)),
      "tokenizer.ggml.scores":(9,(6,[0.0]*len(vocab))),
      "tokenizer.ggml.token_type":(9,(5,[2,3,3]+[6]*256+[1])),
      "tokenizer.ggml.bos_token_id":(4,1),"tokenizer.ggml.eos_token_id":(4,2),
      "tokenizer.ggml.unknown_token_id":(4,0),
    }
    rng=random.Random(42)
    tensors=[]
    def add(name,dims,norm=False):
        count=1
        for d in dims: count*=d
        data=pack(f"{count}f",*([1.0]*count if norm else [rng.uniform(-.1,.1) for _ in range(count)]))
        tensors.append((name,dims,data))
    add("token_embd.weight",[32,len(vocab)])
    add("output_norm.weight",[32],True)
    add("output.weight",[32,len(vocab)])
    for i in range(2):
        p=f"blk.{i}."
        for name,dims in [("attn_q",[32,32]),("attn_k",[32,16]),("attn_v",[32,16]),
                          ("attn_output",[32,32]),("ffn_gate",[32,64]),("ffn_up",[32,64]),("ffn_down",[64,32])]:
            add(p+name+".weight",dims)
        for name in ("attn_norm","ffn_norm"): add(p+name+".weight",[32],True)
    def val(kind,v):
        if kind==8:return string(v)
        if kind==9:
            t,items=v
            return pack("IQ",t,len(items))+b"".join(val(t,x) for x in items)
        return pack({4:"I",5:"i",6:"f"}[kind],v)
    header=b"GGUF"+pack("IQQ",3,len(tensors),len(meta))
    for k,(t,v) in meta.items(): header+=string(k)+pack("I",t)+val(t,v)
    payload=bytearray()
    for name,dims,data in tensors:
        header+=string(name)+pack("I",len(dims))+pack(f"{len(dims)}Q",*dims)+pack("IQ",0,len(payload))
        payload.extend(data)
        payload.extend(b"\0"*((-len(payload))%32))
    header+=b"\0"*((-len(header))%32)
    Path(path).write_bytes(header+payload)

if __name__=="__main__": build(sys.argv[1])
