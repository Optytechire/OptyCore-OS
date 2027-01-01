# OptyCore Native OS (experimental, v0.1)

A separate freestanding x86-64 OS research track, not a Linux distribution.
The existing Linux-based OptyCore remains available for full HIP/ROCm inference.
This initial UEFI PE/COFF executable exits boot services, checks the physical
memory map, runs a deterministic synthetic token-generation smoke test, then
halts. It does not use a Linux kernel, userspace or subsystem at runtime.

This is a bootstrap, not a usable operating system or an LLM runtime.
It still uses firmware-provided page tables and stack, has no disk/GPU driver,
no scheduler, no userspace, no allocator, no real model loader and no security
isolation. Secure Boot signing is not provided. Test only in a VM.

## Build and verification

Install stable Rust with the x86_64-unknown-uefi target on a development host:

```sh
rustup target add x86_64-unknown-uefi
cargo test --manifest-path native-os/Cargo.toml --lib
cargo build --manifest-path native-os/Cargo.toml --release --target x86_64-unknown-uefi --bin optycore-native
```

The GitHub workflow builds the EFI binary and boots it with QEMU/OVMF.
Success requires three serial markers: OPTYCORE_NATIVE_BOOT_OK,
NATIVE_MEMORY_MAP_OK, NATIVE_TOKEN_SMOKE_OK. A timeout after halt is expected.
The synthetic transition model validates control flow, not language quality,
GPU acceleration, or tokens/s. The int8 dot kernel is a scalar reference.

## Architecture priorities

| Layer | Planned implementation | Acceptance criteria |
|---|---|---|
| Boot & memory | Own page tables, physical frame allocator, heap, NUMA topology, interrupt tables | QEMU boot, memory stress, reserve firmware/loader regions |
| Execution | SMP, preemptive scheduling, affinity, separate model and agent domains | multi-core execution, isolation and recovery tests |
| Storage | PCIe enumeration, NVMe, model store, verified GGUF loader | bounded parsing, load weights from disk |
| CPU inference | Scalar reference then SIMD AVX2/AVX-512 where supported; tensor arena; quantized matmul; attention and KV cache | compare logits to reference implementations, test model parity |
| Token runtime | prefill/decode split, streaming, context budget, paged KV, batching | measure TTFT, decode tokens/s, peak memory, latency and numerical correctness |
| GPU | PCIe/IOMMU, DMA, memory mappings, device queues and firmware | hardware-specific tests, vendor documentation and permission |
| APIs | Native model ABI, local IPC, agent scheduler, policy and isolation | stable ABI, permissions, integration tests |

HIP/ROCm and CUDA depend on supported drivers and OS integrations. They
cannot simply be imported into a new kernel. The independent path starts
with CPU inference, then designs accelerator backends and drivers based on
documented device interfaces; existing Linux benchmarks remain a baseline.

References:
- https://uefi.org/specs/UEFI/2.10/07_Services_Boot_Services.html
- https://doc.rust-lang.org/rustc/platform-support/unknown-uefi.html

## v0.2: experimental native accelerator discovery and real model

- Physical frame reservation only from validated conventional UEFI ranges,
  excluding low memory. No physical memory clearing, mappings, recycling or heap.
- PCI mechanism #1 reads vendor/device/class from segment zero. AMD and NVIDIA
  discovery paths distinguish compute/display class hardware; no BAR sizing,
  firmware upload, DMA, GPU memory allocation or command submission. This is
  a probe foundation, not a fully functional GPU driver.
- Optional `real-model` feature runs the MIT Stories260K checkpoint (260K
  parameters) from karpathy/tinyllamas on the CPU, using FP32 RMSNorm, RoPE,
  grouped-query attention, a statically bounded 32-token KV cache, SwiGLU
  and greedy decoding. The checkpoint uses the legacy llama2.c binary format;
  model weights and tokenizer are embedded for this VM experiment, not yet
  loaded from a filesystem. No arbitrary prompt encoder.
- The CI workflow fetches the pinned public checkpoint, verifies its reported
  LFS digest against the downloaded bytes, builds the optional EFI variant
  and checks that its serial output begins with the published reference phrase.
  This is a smoke test, not exhaustive logit equality or a speed measurement.

Sources: https://github.com/karpathy/llama2.c and
https://huggingface.co/karpathy/tinyllamas/tree/0bd21da7698eaf29a0d7de3992de8a46ef624add/stories260K
