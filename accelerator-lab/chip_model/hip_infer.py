"""Train the same tiny ROM bigram and evaluate every token on physical HIP.
Uses the trusted existing integer dense kernel. Host argmax selects next token.
No Linux-free driver or general LLM is claimed.
"""
import argparse,json,os,sys
from pathlib import Path
from train_rom import train,VOCAB
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from network import compile_network
from optycore.accelerator import run
from optycore.accelerator_hip import HIPNetwork

def execute(module,index):
    scores=train()
    n=len(VOCAB)
    plan=compile_network({"layers":[{"weights":[[float(scores[i][j]) for i in range(n)] for j in range(n)],"bias":[0.0]*n,"activation_scale":1.0}]})
    expected=[max(range(n),key=lambda j:scores[i][j]) for i in range(n)]
    sequence=[0]
    with HIPNetwork(plan,module,index) as session:
        handles=[p.value for p in session.mem]
        def step(i):
            x=[int(j==i) for j in range(n)]
            result=session.infer(x)
            assert result["hardware_accelerated"]
            actual=result["accumulators"]
            assert actual==run(plan,x)["accumulators"]
            token=max(range(n),key=lambda j:actual[j])
            assert token==expected[i]
            assert handles==[p.value for p in session.mem]
            return token
        for i in range(n):step(i)
        for _ in range(16):
            sequence.append(step(sequence[-1]))
            if sequence[-1]==1:break
        assert sequence[-1]==1
        report={"device":session.name,"backend":"amd-hip","trained_model":"16-token smoothed bigram",
                "gpu_logits_parity":f"{n}/{n}","resident_buffers_verified":True,
                "generated_sequence":[VOCAB[x] for x in sequence],"sampling":"host greedy"}
    return report

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--module",type=Path,required=True)
    parser.add_argument("--device",type=int,default=0)
    parser.add_argument("--dll-dir",type=Path)
    args=parser.parse_args()
    dll=os.add_dll_directory(str(args.dll_dir.resolve())) if args.dll_dir and os.name=="nt" else None
    try: print(json.dumps(execute(args.module,args.device),indent=2))
    finally:
        if dll:dll.close()
