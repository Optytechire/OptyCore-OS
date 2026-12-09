# CPU inference benchmark — 0.0.2 development VM

## Method

The Ubuntu 24.04.5 LTS release VM used one virtual CPU, 4 GiB RAM and no GPU passthrough. The model was Qwen2.5 0.5B Instruct GGUF Q4_K_M, 491,400,032 bytes, from the official Qwen repository at revision `9217f5db79a29953eb74d5343926648285ec7e67` (SHA-256 `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`). The runner was the official llama.cpp Ubuntu x64 CPU binary from release `b13115` (archive SHA-256 `362cda9b3b237f76df98ab086a7e021decb1528387cbc64fc9a77f923b6e9b24`). Neither binary is distributed with OptyCore.

After the real three-agent workflow, the llama.cpp server was stopped. The benchmark ran:

```bash
./llama-bench -m ../qwen.gguf -p 128 -n 128 -t 1 -r 3 -o json
```

Each prompt-processing and token-generation result is the mean of three repetitions. The [raw JSON](../benchmarks/ubuntu2404-qwen05b-cpu.json) is included in the repository. The same VM and model were used throughout. No GPU backend or competing process was active.

| Workload | Mean throughput | Standard deviation | Samples (tokens/s) |
| --- | ---: | ---: | --- |
| 128 prompt tokens | 106.90 tokens/s | 3.64 | 103.514, 106.437, 110.747 |
| 128 generated tokens | 38.90 tokens/s | 1.06 | 39.607, 39.407, 37.676 |

The loaded llama.cpp server showed approximately 603 MiB resident memory in one process snapshot. OptyCore's 512-token, one-session planner estimated 1.18 GiB total required host memory including a 512 MiB reserve, which is deliberately conservative and is not a measurement of the model alone.

## Debian 13 OptyCore live ISO

The final OptyCore 0.0.2 amd64 live ISO was booted in VirtualBox with one virtual CPU, 4 GiB RAM and no GPU passthrough. A separate read-only test disc held the *same* GGUF file and llama.cpp `b13115` binary; neither is bundled in the public ISO. `libgomp1` was present in the Debian live filesystem. The same benchmark command ran with `-p 128 -n 128 -t 1 -r 3 -o json`; the [raw live-ISO JSON](../benchmarks/debian13-live-qwen05b-cpu.json) is included.

| Workload | Ubuntu VM mean ± SD | OptyCore live ISO mean ± SD | Live ISO samples (tokens/s) |
| --- | ---: | ---: | --- |
| 128 prompt tokens | 106.90 ± 3.64 | 111.54 ± 1.16 | 110.860, 110.878, 112.886 |
| 128 generated tokens | 38.90 ± 1.06 | 39.56 ± 0.46 | 39.691, 39.047, 39.934 |

The two systems ran on the same host and VirtualBox allocation but used different distribution bases and boot media. Three repetitions are too few to establish an optimisation; VM scheduling, caches and thermal state were not controlled. No OptyCore kernel or inference-engine optimisation was applied. These measurements show that the final ISO can run this CPU model and establish a starting point for future matched trials.

## Interpretation

This establishes that a small quantised local model can load and complete a three-agent workflow on the Ubuntu VM, and that the final OptyCore live ISO can run the same CPU benchmark. The throughput is **llama.cpp on each Linux base**, not an OptyCore speedup. OptyCore currently adds orchestration, visibility and planning. A valid improvement claim needs matched baseline and candidate runs on the same hardware, model, context, prompt set, temperature and power conditions, plus quality checks and uncertainty estimates.
