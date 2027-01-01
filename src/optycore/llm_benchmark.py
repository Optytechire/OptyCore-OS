"""Run sequential, reproducible benchmarks on selected local GGUF models."""
import argparse
import json
from pathlib import Path
import subprocess
from .llm_hip import read_model,plan,devices,complete_adaptive,runtime_env

PROMPT="Write three short sentences explaining why testing software is important."
SIZES=("7B","14B","32B")

def suite(server,env,device,models,context=2048,tokens=64,reserve=2048,timeout=300):
    results=[]
    for label in SIZES:
        path=models.get(label)
        entry={"requested_class":label,"status":"missing_weights"}
        results.append(entry)
        if path is None or not path.is_file():
            continue
        try:
            manifest=read_model(path)
            gpu=next((x for x in devices(server,env) if x["id"]==device),None)
            if gpu is None: raise ValueError("Selected ROCm device not found")
            sizing=plan(manifest,gpu["free_mib"],context,reserve,allow_hybrid=True)
            entry.update({"model":manifest["name"],"architecture":manifest["architecture"],
                          "parameter_count_metadata":manifest.get("parameter_count"),
                          "shard_count":manifest["shard_count"],"device":gpu,"placement":sizing})
            r=complete_adaptive(server,path,device,sizing,env,PROMPT,tokens,timeout,allow_hybrid=True)
            timings=r.get("timings") or {}
            if not r["content"] or not isinstance(timings.get("predicted_n"),int) or timings["predicted_n"]<1:
                raise RuntimeError("No verifiable generated tokens")
            entry.update({"status":"passed","offload":r["offload"],
                          "load_seconds":r["load_seconds"],"timings":timings,
                          "runtime_verified":r["runtime_verified"],"attempts":r["attempts"]})
        except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as e:
            entry.update({"status":"failed","error":str(e)[-2000:]})
    return {"prompt":PROMPT,"context":context,"max_tokens":tokens,"results":results,
            "all_passed":all(r["status"]=="passed" for r in results)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--server",type=Path,required=True)
    p.add_argument("--backend-library",type=Path)
    p.add_argument("--device",default="ROCm0")
    for label in SIZES:p.add_argument("--model-"+label.lower(),type=Path)
    p.add_argument("--context",type=int,default=2048)
    p.add_argument("--tokens",type=int,default=64)
    p.add_argument("--timeout",type=int,default=300)
    a=p.parse_args()
    models={label:getattr(a,"model_"+label.lower()) for label in SIZES}
    report=suite(a.server,runtime_env(a.backend_library),a.device,models,a.context,a.tokens,timeout=a.timeout)
    print(json.dumps(report,indent=2))
    return 0 if report["all_passed"] else 1

if __name__=="__main__": raise SystemExit(main())

