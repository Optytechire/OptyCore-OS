# Native HIP/GGUF backend (development branch)

The fixed neural-network HIP code remains independent of this LLM runtime.
OptyCore now exposes a GGUF launcher for an explicitly selected ROCm
device using a trusted local llama-server build. Upstream documentation:
https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md
https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md

The launcher discovers GPU free VRAM, estimates weight and KV size for
dense Llama/Qwen2/Qwen3 models and experimental GPT-OSS, reserves configurable VRAM for runtime
overhead, and requires explicit --allow-hybrid for partial CPU/GPU
placement. Q8_0 KV is optional and requires runtime Flash Attention support.
This is a heuristic, not a guarantee of available RAM, model compatibility,
or memory fit. Numbered split GGUF sets are validated for shard count, index and total tensor count; the estimator sums all shard sizes.

Windows example using the existing Ollama-bundled server and ROCm DLL:

    $env:PYTHONPATH = "src"
    $root = "C:\Users\YOUR_USER\AppData\Local\Programs\Ollama\lib\ollama"
    python -m optycore.llm_hip --server "$root\llama-server.exe" --backend-library "$root\rocm_v7_1\ggml-hip.dll" --model model.gguf --context 4096 --allow-hybrid

Add --prompt-file prompt.txt --tokens 64 to run one completion. This
starts an authenticated loopback-only process, checks the reported GPU
layer offload, makes an HTTP completion request, then stops the process.
No cloud endpoint or model download is involved. Explicitly select ROCm1
instead if that is the intended GPU. The Linux equivalent uses a
HIP-enabled llama-server and optional shared backend library.

## Physical smoke test (2027-01-01)

- AMD Radeon RX 9060 XT, ROCm0: 16304 MiB total, 16158 MiB free at discovery.
- Existing ROCm 7.1 bundled backend, local Windows host.
- Deterministically generated untrained GGUF Llama fixture: 2 transformer
  blocks, 32 hidden dimension, 148672 bytes. Not a trained model.
- F16 KV, context 128, reported offload 3/3 including output layer.
- HTTP completion successfully returned 4 generated tokens, repeated in a second full-offload run.
- An explicit partial-offload trial used the same fixture with 1/3 layers on ROCm0 and produced 4 tokens successfully. This confirms hybrid execution for the fixture only.
- No larger trained GGUF was available for a physical benchmark.
  The unit tests use simulated metadata, including a 20 GiB hybrid case.
  No token rate extrapolation from the tiny smoke fixture is valid.

To recreate the fixture:

    python accelerator-lab/make_gguf_smoke.py accelerator-lab/build/smoke.gguf

The fixture is random and its output is not meaningful language.

## 7B / 14B / 32B benchmark suite

Run against local GGUF weights, specifying the first shard for split sets:

    python -m optycore.llm_benchmark --server "$root\llama-server.exe" --backend-library "$root\rocm_v7_1\ggml-hip.dll" --model-7b path/to/7b.gguf --model-14b path/to/14b.gguf --model-32b path/to/32b.gguf

The suite runs one model at a time, records actual offload, load seconds,
prompt and generated-token timings, and returns a nonzero exit if any
model is missing or fails. Requested class labels are not independently
validated parameter counts. Qwen's official Qwen2.5 GGUF releases exist
for all three classes. No matching local weights were found; both
Hugging Face and Ollama registry DNS lookup failed in the execution
environment. The suite correctly returned missing_weights for all three.
The physical synthetic-model regression continued to pass (3/3 layers).

## GPT-OSS 20B real GPU test (same physical RX 9060 XT)

An existing local GPT-OSS 20B MXFP4 model (12,109,565,632 bytes)
was available in LM Studio. At 512 context, F16 KV and 24 generated tokens:

| Trial | Reported offload | Result |
| --- | --- | --- |
| First full-offload attempt | requested 25/25 | GPU buffer allocation failed |
| Explicit hybrid, software-testing prompt | 12/25 | 24 tokens, 11.82 generated tokens/s, load 18.265 s |
| Full-offload repeat, hello prompt | 25/25 | 24 tokens, 67.19 generated tokens/s, load 28.797 s |

Different prompts and transient allocation behavior make these smoke
tests unsuitable as controlled performance comparisons. Reported
layer offload does not imply every allocation or operation is on GPU.
A bounded retry mechanism now reduces the layer request only on explicit
GPU allocation OOM, only when hybrid is authorized, and never to zero.
Retry logic is unit tested; the full repeat succeeded without a retry.

A further physical test with existing Gemma 3 27B QAT Q4_0 weights
(15,567,396,544 bytes), manually selected 24/63 layers at context 512:
24 generated tokens, 3.39 tokens/s, load 55.125 s. This was an explicit
manual hybrid test, not yet support in the automated memory planner.
