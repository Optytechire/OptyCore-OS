"""Train an original tiny count-based token predictor and export ROM data.
Each row holds learned next-token frequency scores (uint8).
This is a fixed-vocabulary bigram language model, not a Transformer.
"""
from pathlib import Path
import json
import sys
VOCAB=["<bos>","<eos>","optycore","runs","local","models","uses","memory",
       "efficiently","processes","tokens","on","device","keeps","data","private"]
CORPUS=[
    "optycore runs local models",
    "optycore runs local models",
    "optycore runs local models",
    "optycore uses memory efficiently",
    "optycore uses memory efficiently",
    "optycore processes tokens on device",
    "optycore keeps data private",
    "local models uses memory efficiently",
    "device keeps data private",
    "optycore processes tokens efficiently",
]
def train():
    n=len(VOCAB)
    scores=[[1]*n for _ in range(n)]
    ids={word:i for i,word in enumerate(VOCAB)}
    for line in CORPUS:
        seq=[0]+[ids[word] for word in line.split()]+[1]
        for a,b in zip(seq,seq[1:]): scores[a][b]+=1
    scores[1][1]+=1
    return scores
def export(out):
    out.mkdir(parents=True,exist_ok=True)
    scores=train()
    assert all(0<=x<=255 for row in scores for x in row)
    greedy=[max(range(len(VOCAB)),key=lambda i:row[i]) for row in scores]
    (out/"weights.hex").write_text("".join(f"{x:02x}\n" for row in scores for x in row))
    (out/"expected.hex").write_text("".join(f"{x:x}\n" for x in greedy))
    seq=[0]
    for _ in range(16):
        seq.append(greedy[seq[-1]])
        if seq[-1]==1:break
    assert seq[-1]==1
    (out/"model.json").write_text(json.dumps({"format":"optycore-rom-bigram-v1","vocab":VOCAB,"scores":scores,"greedy_sequence":[VOCAB[x] for x in seq]},indent=2)+"\n")
    print(" ".join(VOCAB[x] for x in seq))
if __name__=="__main__":export(Path(sys.argv[1]))
