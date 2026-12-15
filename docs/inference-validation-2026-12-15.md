# OptyCore OS inference validation

Tested on 15 December 2026.

## Linux release checks

The OptyCore development snapshot passed **48 automated tests** and the packaged launcher smoke test for evaluation, metrics, queueing, protocol, workflows and human approval. The launcher, Debian package and source ZIP reproduced byte for byte. The verification command was `python3 scripts/check_release.py` from the tested source tree.

The tested development snapshot was based on `06cd67bfa925f4829036f1313bf3d55a40d6f038` with the local inference tuning changes. The artifact hashes identify the tested build.

| Artifact | SHA-256 |
| --- | --- |
| Python launcher | `99c76a0dc5e9cc28f2cc2b1a9f2db4161184227c1eba820a5fcf0cc66f9cd36c` |
| Debian package | `3a7951a56191897ce05a411d6a32157ac6e79edc69ae62215c0df5f5f37ca85a` |

## CPU and AMD Radeon throughput

The benchmark ran on Debian 13 under WSL2 with a Ryzen 5 7600X and a physical Radeon RX 9060 XT. GPU runs used ROCm 10.0 on `ROCm0`. All runs used the same Qwen2.5 0.5B Instruct Q4_K_M GGUF, a 4,096-token server context, four generation threads and 12 prompt threads. Each placement had one warm-up request followed by four measured requests with the same 472-token prompt and 128 generated tokens. Temperature was set to zero and request prompt caching was disabled. [llama.cpp b13132](https://github.com/ggml-org/llama.cpp/releases/tag/b13132) · [Qwen model](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF)

| Placement | Generated tokens/s, mean ± sample SD |
| --- | ---: |
| CPU only, before | 85.33 ± 1.05 |
| CPU and ROCm, 12 GPU layers | 119.40 ± 3.92 |
| Full ROCm offload | 241.20 ± 17.72 |
| CPU only, after | 85.59 ± 0.72 |

Offloading 12 layers raised throughput by **39.5%** over the faster CPU-only run. Full ROCm offload achieved **2.82×** the faster CPU-only throughput. The benchmark client records generation timing from llama.cpp. Native Linux driver performance and other models and GPUs remain unmeasured. [Individual measurements and model checksum](../benchmarks/inference-results-2026-12-15.json)

## Run the benchmark

Start a compatible local llama.cpp server and set `SERVER` and `MODEL` to the executable and GGUF file. For CPU, use the CPU build with `DEVICE=none` and `LAYERS=0`. For the two GPU runs, use the ROCm build with the device ID reported by `llama-server --list-devices` and `LAYERS=12` or `LAYERS=all`.

```sh
"$SERVER" --model "$MODEL" --ctx-size 4096 --threads 4 --threads-batch 12 \
  --host 127.0.0.1 --port 8080 --offline --no-webui --device "$DEVICE" --gpu-layers "$LAYERS"
```

Once the model is ready, run the benchmark from the repository root. Restart the server between placements and repeat the CPU run after the GPU runs.

```sh
python3 benchmarks/measure_local_generation.py --port 8080 --samples 4
```
