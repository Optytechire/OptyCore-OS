"""Explicit ROCm GGUF inference using a trusted local llama-server executable."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile
import time
import urllib.request

MIB = 1024**2
DEVICE_RE = re.compile(r"^\s*(ROCm\d+):\s*(.*?)\s*\((\d+) MiB,\s*(\d+) MiB free\)", re.M)
OFFLOAD_RE = re.compile(r"offloaded\s+(\d+)/(\d+)\s+layers to GPU", re.I)


def runtime_env(backend: Path | None = None):
    env = os.environ.copy()
    # Do not inherit settings that could override the requested GPU placement.
    for key in list(env):
        if key.startswith("LLAMA_ARG_"):
            del env[key]
    if backend:
        backend = backend.absolute()
        if not backend.is_file():
            raise ValueError("Backend must be a local shared library.")
        env["GGML_BACKEND_PATH"] = str(backend)
        env["PATH"] = str(backend.parent) + os.pathsep + env.get("PATH", "")
    return env


def devices(server: Path, env: dict):
    result = subprocess.run([str(server.absolute()), "--list-devices"],
                            env=env, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError("Device discovery failed: " + result.stderr[-2000:])
    return [{"id": a, "name": b, "total_mib": int(c), "free_mib": int(d)}
            for a,b,c,d in DEVICE_RE.findall(result.stdout + "\n" + result.stderr)]



def read_model(path: Path):
    """Validate all GGUF shards and count the complete file set, not just shard one."""
    from .gguf import read_gguf
    match=re.fullmatch(r"(.+)-(\d{5})-of-(\d{5})\.gguf",path.name,re.I)
    manifest=read_gguf(path)
    metadata=manifest["metadata"]
    if not match:
        if metadata.get("split.count",1)!=1:
            raise ValueError("Split GGUF requires standard numbered shard filenames.")
        return dict(manifest,shard_count=1)
    stem,index,count=match.groups()
    count=int(count)
    if int(index)!=1 or not 2<=count<=128:
        raise ValueError("Select the first shard of a complete numbered GGUF set.")
    expected=metadata.get("split.tensors.count")
    if type(expected) is not int or expected<1:
        raise ValueError("Split GGUF is missing total tensor count.")
    size=tensors=0
    for i in range(1,count+1):
        shard=path.with_name(f"{stem}-{i:05d}-of-{count:05d}.gguf")
        m=manifest if i==1 else read_gguf(shard,require_architecture=False)
        md=m["metadata"]
        if md.get("split.no")!=i-1 or md.get("split.count")!=count:
            raise ValueError(f"GGUF shard metadata mismatch: {shard.name}")
        if m["architecture"] not in (None,manifest["architecture"]):
            raise ValueError("GGUF shard architecture mismatch.")
        if md.get("split.tensors.count",expected)!=expected:
            raise ValueError("GGUF shard total tensor metadata mismatch.")
        size+=m["file_bytes"]
        tensors+=m["tensor_count"]
    if tensors!=expected:
        raise ValueError("GGUF tensor count mismatch across shards.")
    return dict(manifest,file_bytes=size,tensor_count=tensors,shard_count=count)

def plan(manifest: dict, free_mib: int, context: int, reserve_mib: int = 2048,
         cache: str = "f16", allow_hybrid: bool = False):
    if not 128 <= context <= 131072 or not 512 <= reserve_mib < free_mib:
        raise ValueError("Invalid context or available VRAM/reserve.")
    if cache not in ("f16", "q8_0"):
        raise ValueError("Unsupported KV cache.")
    if manifest["architecture"] not in ("llama", "qwen2", "qwen3", "gpt-oss"):
        raise ValueError("Memory planner supports Llama/Qwen2/Qwen3 and experimental GPT-OSS only.")
    m=manifest["metadata"]
    prefix=manifest["architecture"]+"."
    def integer(key):
        value=m.get(prefix+key)
        if type(value) is not int or value <= 0:
            raise ValueError("Missing or invalid GGUF metadata: "+prefix+key)
        return value
    layers=integer("block_count")
    heads=integer("attention.head_count")
    kvheads=integer("attention.head_count_kv")
    emb=integer("embedding_length")
    if (emb % heads and (prefix+"attention.key_length" not in m or prefix+"attention.value_length" not in m)) or heads % kvheads or context > integer("context_length"):
        raise ValueError("Unsupported attention dimensions or context exceeds model metadata.")
    k=m.get(prefix+"attention.key_length",emb//heads)
    v=m.get(prefix+"attention.value_length",emb//heads)
    if any(type(x) is not int or x <= 0 for x in (k,v)):
        raise ValueError("Invalid KV dimensions.")
    # Q8_0 has 32 int8 values and a 2-byte block scale; conservatively round head dimensions.
    storage=lambda n: 2*n if cache=="f16" else ((n+31)//32)*34
    kv_bytes=context*layers*kvheads*(storage(k)+storage(v))
    weights=manifest["file_bytes"]
    budget=(free_mib-reserve_mib)*MIB
    if budget >= weights+kv_bytes:
        gpu_layers=layers+1
    elif allow_hybrid:
        # Estimate using total file size distributed across layers. Actual tensor sizes vary.
        gpu_layers=min(layers,(budget*layers)//(weights+kv_bytes))
    else:
        raise ValueError("Estimated model and KV cache exceed VRAM; explicitly allow hybrid or reduce context.")
    if gpu_layers < 1:
        raise ValueError("Insufficient estimated VRAM for at least one layer.")
    return {"gpu_layers":gpu_layers,"model_layers":layers,"context":context,"cache":cache,
            "model_file_mib":round(weights/MIB,2),"estimated_kv_mib":round(kv_bytes/MIB,2),
            "free_mib":free_mib,"reserve_mib":reserve_mib,"hybrid":gpu_layers<layers+1,
            "estimate_only":True}


def verify_offload(log: str, requested: int):
    matches=OFFLOAD_RE.findall(log)
    if not matches:
        raise RuntimeError("Runtime did not report GPU layer offload.")
    actual,total=map(int,matches[-1])
    if not 0 < actual <= total or actual < min(requested,total):
        raise RuntimeError(f"GPU offload below requested: {actual}/{total}, requested {requested}")
    return {"gpu_layers":actual,"total_layers":total,"all_layers":actual==total}


def complete(server, model, device, placement, env, prompt, tokens=32, timeout=180):
    if not 1 <= tokens <= 4096 or not 5 <= timeout <= 3600:
        raise ValueError("Invalid token limit or timeout.")
    if not re.fullmatch(r"ROCm\d+",device):
        raise ValueError("Explicit ROCm device required.")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    command=[str(server.absolute()), "--model",str(model.absolute()),
             "--device",device,"--n-gpu-layers",str(placement["gpu_layers"]),
             "--ctx-size",str(placement["context"]),"--parallel","1",
             "--cache-type-k",placement["cache"],"--cache-type-v",placement["cache"],
             "--host","127.0.0.1","--port",str(port),"--log-verbosity","5"]
    if placement["cache"]=="q8_0":
        command += ["--flash-attn","on"]
    # Independent temporary log; no user prompt is passed on the process command line.
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    started=time.monotonic()
    deadline=started+timeout
    with tempfile.TemporaryDirectory() as tmp:
        log_path=Path(tmp)/"runtime.log"
        key=secrets.token_urlsafe(32)
        key_path=Path(tmp)/"api.key"
        key_path.write_text(key+"\n",encoding="ascii")
        command += ["--api-key-file",str(key_path)]
        with log_path.open("wb") as stream:
            proc=subprocess.Popen(command,env=env,stdout=stream,stderr=subprocess.STDOUT)
            try:
                while time.monotonic()<deadline:
                    log=log_path.read_text(encoding="utf-8",errors="replace")
                    if proc.poll() is not None:
                        raise RuntimeError("llama-server exited: "+log[-3000:])
                    # Reject CPU-only inference even if the HTTP server is healthy.
                    if OFFLOAD_RE.search(log):
                        offload=verify_offload(log,placement["gpu_layers"])
                        try:
                            with opener.open(urllib.request.Request(f"http://127.0.0.1:{port}/health",headers={"Authorization":"Bearer "+key}),timeout=1) as r:
                                if json.load(r).get("status")=="ok":
                                    break
                        except (OSError,ValueError):
                            pass
                    time.sleep(.2)
                else:
                    raise TimeoutError("Timed out waiting for ROCm model load: "+log[-3000:])
                load_seconds=time.monotonic()-started
                body=json.dumps({"prompt":prompt,"n_predict":tokens,"temperature":0,"stream":False}).encode()
                req=urllib.request.Request(f"http://127.0.0.1:{port}/completion",data=body,
                                          headers={"Content-Type":"application/json","Authorization":"Bearer "+key})
                with opener.open(req,timeout=max(1,deadline-time.monotonic())) as r:
                    result=json.load(r)
                if not isinstance(result.get("content"),str):
                    raise RuntimeError("Missing completion content.")
                return {"device":device,"offload":offload,"content":result["content"],
                        "timings":result.get("timings"),"load_seconds":round(load_seconds,3),"runtime_verified":True}
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try: proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()



def complete_adaptive(server,model,device,placement,env,prompt,tokens=32,timeout=180,*,allow_hybrid=False):
    """Retry only explicit allocation failures and never drop to zero GPU layers."""
    requested=placement["gpu_layers"]
    attempts=[]
    for _ in range(4):
        try:
            actual=dict(placement,gpu_layers=requested,hybrid=requested<placement["model_layers"]+1)
            result=complete(server,model,device,actual,env,prompt,tokens,timeout)
            attempts.append({"requested_gpu_layers":requested,"status":"passed"})
            return dict(result,attempts=attempts)
        except RuntimeError as exc:
            message=str(exc).lower()
            oom=("out of memory" in message and ("allocate" in message or "allocating" in message))
            if not (allow_hybrid and oom and requested>1):
                raise
            attempts.append({"requested_gpu_layers":requested,"status":"gpu_allocation_failed"})
            requested=max(1,requested//2)
    raise RuntimeError("GPU allocation failed after bounded hybrid retries.")

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--server",type=Path,required=True)
    p.add_argument("--backend-library",type=Path)
    p.add_argument("--device",default="ROCm0")
    p.add_argument("--model",type=Path)
    p.add_argument("--context",type=int,default=2048)
    p.add_argument("--reserve-mib",type=int,default=2048)
    p.add_argument("--cache",choices=["f16","q8_0"],default="f16")
    p.add_argument("--allow-hybrid",action="store_true")
    p.add_argument("--prompt-file",type=Path,help="If omitted, only list devices and estimate placement.")
    p.add_argument("--tokens",type=int,default=32)
    p.add_argument("--timeout",type=int,default=180)
    a=p.parse_args(argv)
    try:
        env=runtime_env(a.backend_library)
        found=devices(a.server,env)
        selected=next((d for d in found if d["id"]==a.device),None)
        if selected is None: raise ValueError(f"ROCm device not found: {a.device}")
        result={"devices":found,"selected":selected}
        if a.model:
            manifest=read_model(a.model)
            sizing=plan(manifest,selected["free_mib"],a.context,a.reserve_mib,a.cache,a.allow_hybrid)
            result["placement"]=sizing
            if a.prompt_file:
                result["completion"]=complete_adaptive(a.server,a.model,a.device,sizing,env,
                    a.prompt_file.read_text(encoding="utf-8"),a.tokens,a.timeout,allow_hybrid=a.allow_hybrid)
        elif a.prompt_file:
            raise ValueError("A model is required for completion.")
        print(json.dumps(result,indent=2))
        return 0
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as e:
        p.exit(2,f"ROCm inference error: {e}\n")


if __name__=="__main__":
    raise SystemExit(main())






