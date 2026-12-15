# AI inference benchmarks

[Linux CPU and AMD Radeon validation, 15 December 2026](inference-validation-2026-12-15.md)

## Local inference calibration on Ryzen 7600X and Radeon RX 9060 XT

The unreleased inference build was tested with llama.cpp b13132 and Qwen2.5 0.5B Instruct Q4_K_M under Debian 13 on WSL2. Its CPU and ROCm calibrations kept the default generation settings. Six CPU threads led the exploratory sweep.

The full ROCm service averaged 238.19 ± 15.22 generated tokens/s across four requests. In a separate test, a 12-layer GPU offload at a 4,096-token server context produced 112.59 ± 3.26 generated tokens/s. The CPU-only runs bracketing that test produced 83.17 ± 2.29 and 82.38 ± 0.47. The mixed configuration generated 35.4% more tokens per second than the faster CPU-only run. Each mixed test used a 472-token prompt and generated 128 tokens per measured request. [Configuration](INFERENCE.md)

## Inference launcher validation — 2026-12-13

The Ubuntu 24.04 WSL2 guest ran the pinned llama.cpp `b13132` CPU build on the Ryzen 5 7600X host. Optional CPU calibration used four 128-token generation samples for each group. Four threads produced **87.31 and 87.40 tokens/s** in the two default groups, while six threads produced **92.54 tokens/s**. The gain did not clear the calibration margin after accounting for variability, so the saved profile kept four generation threads and the launcher loaded that profile on the next run. The guest had no usable Vulkan device. A separate startup failure test simulated an accelerator that exited and verified successful CPU generation through the normal chat endpoint.

On the Windows host, the same tagged llama.cpp Vulkan build ran Qwen2.5 0.5B Q4_K_M at four CPU threads. Each configuration used four samples with 128 prompt and 128 generated tokens. These results measure the native Windows backends.

| Backend | Generation, mean ± sample SD |
| --- | ---: |
| AMD Radeon RX 9060 XT, Vulkan | 449.56 ± 51.88 tokens/s |
| Ryzen 5 7600X, CPU | 98.34 ± 1.85 tokens/s |
| Integrated Radeon, Vulkan | 23.35 ± 0.01 tokens/s |

The discrete GPU was 4.57 times as fast as the CPU in this test, while the integrated GPU was slower than the CPU. OptyCore's automatic policy leaves devices reported as shared-memory Vulkan GPUs opt-in. The Linux GPU release gate requires compatible native hardware or GPU passthrough.

## Ubuntu 24.04 development VM, 0.0.6 workflow candidate — 2026-12-12

A local CPU-only, one-vCPU VirtualBox check used llama.cpp `b13115`, Qwen2.5 0.5B Q4_K_M, a fixed prompt, temperature zero, disabled prompt caching, one warmup per configuration, and three 128-token `/completion` samples each. Only the server thread count changed:

| Server threads | Generation mean ± sample SD | Samples (tokens/s) | Four-step workflow wall time |
| --- | ---: | --- | ---: |
| 1 | **39.95 ± 0.08 tokens/s** | 39.971, 40.016, 39.861 | 5.408 s |
| 2 | 35.21 ± 0.18 tokens/s | 35.264, 35.354, 35.011 | 5.749 s |

One thread generated 13.5% more tokens/s than two threads for this small one-vCPU test. The image's existing `nproc` selection uses one thread on a one-vCPU guest; this check validates that choice rather than introducing a new inference-engine optimisation. Both real planner → writer → reviewer → reviser runs reached `awaiting_approval`. See the [one-thread record](../benchmarks/ubuntu2404-v006-workflow-cpu-1thread.json) and [two-thread record](../benchmarks/ubuntu2404-v006-workflow-cpu.json).

This is a functioning CPU and workflow check, not a measured acceleration. The earlier installed-image results used a different llama.cpp build, virtual CPU allocation and prompt, so their rates are not a matched baseline. The new per-step budgets constrain requested output and handoff size; no increase in raw model token throughput has been demonstrated. A matched performance and quality trial remains a release gate before claiming an AI performance improvement.

## Windows host GPU check — 2026-12-10

The host's AMD Radeon RX 9060 XT was measured with the official [llama.cpp b13132 Vulkan build](https://github.com/ggml-org/llama.cpp/releases/tag/b13132) and the official [Qwen2.5 0.5B Instruct Q4_K_M GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF). Archive SHA-256: `19059082b3e4d7bc300a0283c15238fb0e3050d366195a4d1248df429b3c33fa`; model SHA-256: `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`. Both runs used 128 prompt tokens, 128 generated tokens, three repetitions and four CPU threads. The GPU run selected `Vulkan0` and 99 offload layers; the CPU run used zero GPU layers on the same host and runner.

| Workload | RX 9060 XT Vulkan mean ± SD | Same-host CPU mean ± SD |
| --- | ---: | ---: |
| Prompt processing | 11,628.08 ± 336.17 tokens/s | 1,915.40 ± 13.40 tokens/s |
| Token generation | 396.70 ± 29.01 tokens/s | 64.79 ± 16.65 tokens/s |

The generation ratio is about 6.1× for this small benchmark. The [raw summary](../benchmarks/windows-host-rx9060xt-vulkan-qwen05b.json) records the settings and GPU samples. **This ran on Windows, outside the OptyCore VM.** VirtualBox did not expose a compute GPU to the guest, so there is no OptyCore GPU throughput result. The test does not show a whole-system speed gain, quality improvement or performance on larger models.

## Installed OptyCore 0.0.4 CPU check — 2026-12-10

The final installed 0.0.4 ISO used the same bundled llama.cpp `b13132` CPU server, Qwen2.5 0.5B Q4_K_M model, one-vCPU/4 GiB VirtualBox configuration, 201-token prompt and 64-token generation request as the 0.0.3 check below. Prompt caching was disabled and temperature was zero. One warmup preceded three measured requests. The server-reported rates were:

| Workload | 0.0.4 mean ± sample SD | 0.0.4 samples (tokens/s) | 0.0.3 mean ± sample SD |
| --- | ---: | --- | ---: |
| Prompt processing | 112.37 ± 0.85 tokens/s | 113.013, 112.678, 111.410 | 112.25 ± 0.47 tokens/s |
| Token generation | 38.95 ± 0.35 tokens/s | 38.886, 38.641, 39.328 | 39.13 ± 0.69 tokens/s |

The [0.0.4 measurement record](../benchmarks/debian13-installed-v004-qwen05b-cpu.json) preserves the samples. These were separate VM installations and only three requests each. Their small differences do not establish a performance improvement or regression. Neither VM exposed a compute GPU.

## Installed OptyCore 0.0.3 CPU check — 2026-12-10

The installed Debian 13 image ran its bundled llama.cpp `b13132` CPU server and Qwen2.5 0.5B Q4_K_M model in a VirtualBox VM with one vCPU, 4 GiB RAM and no compute GPU. A local `/completion` request used a 201-token prompt, 64 requested generated tokens, temperature 0 and prompt caching disabled. After one warmup, three identical requests returned these server-reported rates:

| Workload | Mean ± sample SD | Samples (tokens/s) |
| --- | ---: | --- |
| Prompt processing | 112.25 ± 0.47 tokens/s | 111.794, 112.731, 112.222 |
| Token generation | 39.13 ± 0.69 tokens/s | 39.778, 39.205, 38.402 |

The [measurement record](../benchmarks/debian13-installed-v003-qwen05b-cpu.json) preserves the settings and rounded samples. These are server timings, excluding HTTP round-trip time. A single idle snapshot showed about 628 MiB resident memory for `llama-server` and about 3.0 GiB available in the 4 GiB VM. The sample is too small to establish an optimisation, and the request size differs from the 0.0.2 benchmark below.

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
