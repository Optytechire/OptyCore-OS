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

## v0.3: quantized GGUF and accelerator resource inspection

- Bounded little-endian GGUF v3 reader, supports F32, F16, Q4_0 and Q8_0
  tensor values, row-aligned scalar matrix-vector multiplication with FP32
  accumulation. Unknown formats (including K-quants) are not executable.
- The CI converter creates mixed F32/Q4_0 and F32/Q8_0 GGUF files from the
  same pinned trained Stories260K model and the independent CPU decoder runs
  both, with its separate tokenizer and fixed 32-token context. This is not
  general GGUF architecture support, standalone tokenizer loading, or a full
  llama.cpp-compatible export. Nonaligned rows and normalization stay F32.
- PCI discovery now inspects assigned BAR addresses and the legacy capability
  chain for PCIe/MSI/MSI-X without mutating configuration registers. The device
  is not initialized; no mapping, GPU execution, DMA or interrupt enable.
- The older HIP host launcher remains an independent, supported-OS path.
  GPU execution under the native kernel still requires device-specific
  firmware, IOMMU mappings, queues and native driver development.

Reference: https://github.com/ggml-org/ggml/blob/master/docs/gguf.md

## v0.4: memory policy, IOMMU discovery and preloaded appliance

- The VRAM allocator owns page-aligned address-space reservations, distinct
  owners, handles with monotonic identities and bounded reusable entries.
  Its capacity in the smoke test is simulated; no physical VRAM is assigned.
- DMA policy validates requester, ownership, page alignment, address width,
  overlap, permission and mapping lifetime. It is not a hardware DMA mapper.
  Hardware bus mastering remains untouched. Pinned ranges are software
  reservations, not verified DMA pins. No page-table or IOTLB programming.
- UEFI ACPI 2 RSDP/XSDT discovery verifies checksums and limits reads to ACPI
  reclaim/NVS descriptors. DMAR and IVRS parsers enumerate register units.
  The VM has an emulated Intel IOMMU; AMD IVRS is tested with fixtures.
  The native kernel does not enable translation or interrupt remapping yet.
- FP16 KV cache stores 20,480 bytes instead of 40,960 for the fixed 32-token
  Stories260K runtime. Quantized matvec prequantizes each 32-value activation
  block once, accumulates INT8×INT4/INT8 in INT32, rescales to FP32.
  Scalar reference remains available. No claimed throughput improvement
  until measured on representative hardware.
- The appliance feature embeds only the Q4_0 mixed GGUF model and tokenizer
  in an EFI executable and automatically generates a short completion at boot,
  without a filesystem model load or Linux. No general assistant interface.
  CI tests a VM-only variant using an explicit QEMU debug-exit port and
  separately builds a standalone unsigned experimental EFI with no such port.
  Only use an emulator for now.

References: UEFI 2.10 configuration tables; QEMU intel-iommu device;
Intel VT-d DMAR and AMD IOMMU IVRS ACPI formats.

## v0.5: physical-format table images and assigned BARs

- Bounded Intel VT-d legacy root/context tables and 39-bit second-level
  4 KiB page tables, plus AMD three-level I/O page tables and DTE images.
  Reference walker checks permissions and unmapped IOVAs; errors invalidate
  the build. Production images do not install these tables.
- Before quitting firmware, the kernel snapshots resource lengths through
  read-only UEFI PCI I/O GetBarAttributes. A BAR is not VRAM capacity.
  The aperture binding requires separate vendor-confirmed linear VRAM
  geometry; ownership and visible-window limits are validated before
  resolving a bus address. No physical GPU aperture is mapped yet.
- VM-test-only live Intel remapping experiment on QEMU q35 with EDU.
  The test builds aligned tables, maps separate read/write IOVAs, installs
  a root pointer, invalidates translations, enables remapping, performs an
  EDU DMA round trip, compares the buffer contents, and disables bus
  mastering/remapping. It is not a GPU submission test. AMD hardware
  DTE installation, device scopes, multi-domain requester isolation,
  hardware interrupts and GPU firmware remain future work.
- Production appliance excludes the VM-only device programming and exit
  port features. Never boot experimental VM test binaries on real hardware.

References: Intel VT-d architecture specification;
https://www.amd.com/content/dam/amd/en/documents/processor-tech-docs/specifications/48882_IOMMU.pdf
https://www.qemu.org/docs/master/specs/edu.html
https://uefi.org/specs/UEFI/2.10/14_Protocols_PCI_Bus_Support.html

## v0.6
A four-level supervisor paging image supports 4KiB and 2MiB pages with
write/execute permissions; a VM-only fixture briefly switches CR3 to its own
256MiB identity map, accesses a sentinel and restores firmware paging.
The standalone EFI does not switch CR3 yet. No user-mode isolation or
real hardware boot validation.
AMD/NVIDIA software queue admission binds PCI discovery, validates
VRAM ownership and range, rejects overlaps, rechecks allocations on dequeue
and tracks sequence/fence lifecycle. Native device submissions are explicitly
disabled. Pinning, completion interrupts, GSP/AMD firmware, real vendor
packet formats and hardware validation remain required.
