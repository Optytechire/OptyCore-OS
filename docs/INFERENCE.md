# Local inference on OptyCore OS

Desktop starts llama.cpp when a user signs in. Opty and the workflow worker use the same local endpoint at `http://127.0.0.1:8080`, with the model alias `opty-core-default`.

## Automatic selection

- The amd64 image includes pinned CPU and Vulkan builds of llama.cpp. The launcher checks operator-installed runners in `/usr/lib/optycore/inference/rocm` and `/usr/lib/optycore/inference/cuda` before the bundled Vulkan runner. Each needs its matching Linux driver and runtime libraries. Supply `--accelerator-dir` to choose a different installation explicitly.
- OptyCore excludes software renderers. Automatic selection leaves 768 MiB above the GGUF file size for the default context, buffers, and Desktop. The actual model load remains the final check. Devices reported by Vulkan as using shared memory require an explicit `--device`.
- The GPU runs all model layers when the selected device can start the server. If no eligible GPU is visible, the GPU server fails startup, or the running GPU process exits with an error, OptyCore uses the CPU runner. Requests in flight when a GPU crashes may fail and need to be retried.
- CPU thread selection respects Linux affinity and readable cgroup quotas. Generation starts with up to four available physical cores, while prompt processing may use up to 12 logical CPUs. Calibration can choose a different generation setting for the current model and machine.

## Inspect or override

```sh
optycore inference-serve --plan
optycore inference-serve --tune-cpu
optycore inference-serve --tune-accelerator
optycore inference-serve --backend cpu --threads 4 --batch-threads 8 --port 8088
optycore inference-serve --accelerator-dir /opt/llama-vulkan --device Vulkan0 --port 8088
optycore inference-serve --accelerator-dir /opt/llama-rocm --device ROCm0 --tune-accelerator
optycore inference-serve --device ROCm0 --gpu-layers 16 --context 4096 --port 8088
```

Use a free port when the Desktop server is already running. A manually started instance can use a compatible local GGUF passed with `--model`. The default context is 2,048 tokens. An explicit `--device` and `--gpu-layers` can place part of a larger model on a memory-constrained GPU. The remaining layers run on the CPU. Set `OPTYCORE_INFERENCE_BACKEND=cpu` in the Openbox session environment before login to start the built-in server in CPU mode.

## Calibrate for the current model

Run calibration while the machine is idle. It needs a compatible `llama-bench` beside `llama-server`. CPU calibration compares physical-core and logical-thread counts and measures 128 generated tokens with an already populated context. Accelerator calibration tests host generation threads and Flash Attention. It measures prompt processing with the configured batch threads and generation with a populated context. Every candidate uses the same GGUF and cache precision. The generation workload uses up to 512 tokens of existing context.

Calibration brackets the candidate measurements with two runs at default settings. A candidate needs a generation mean at least 5% above both defaults, with a one-standard-deviation band entirely above both runs. GPU candidates must also keep prompt throughput within 5% of the slower default run. Results are saved per model and runner in `~/.config/optycore/` or the XDG configuration directory. GPU profiles also include the device, context length, layer placement and batch threads. An explicit `--threads` takes precedence. GPU startup retries with the default settings if the calibrated settings fail to start.

On a standalone Debian or Ubuntu package, supply a compatible llama.cpp `llama-server` with `--cpu-dir`. `--accelerator-dir` supports a compatible build installed by the operator, such as CUDA for NVIDIA, ROCm for AMD, or a Vulkan build for the appropriate Linux architecture. Use that build's `--list-devices` to find a valid local identifier. A device named explicitly bypasses OptyCore's free-memory heuristic and can still fail loading. The OS does not fetch models, binary runners or vendor drivers at login.

## Compatibility and measurements

Vulkan availability depends on the Linux kernel, firmware, Vulkan driver and access to the device. The Debian image includes Mesa Vulkan and graphics firmware packages. A card that needs a newer kernel or a vendor driver needs that support in Linux before OptyCore can use it. The bootable image recipe currently targets amd64. Other architectures need a matching Linux runner and package dependencies. Models served by remote providers use the inference settings of the remote server. [Benchmarks](BENCHMARKS.md)

The 0.0.6 packaged launcher served a real chat request on the physical Radeon RX 9060 XT through AMD ROCm on Debian 13 under WSL2. With Qwen2.5 0.5B Instruct Q4_K_M and llama.cpp b13132, four runs averaged 243.59 ± 37.64 generated tokens/s and 5,921.70 ± 2,130.99 prompt tokens/s with 128 tokens per phase. The measurements apply to the WSL2 ROCm path. Native Debian Vulkan performance remains unmeasured.
