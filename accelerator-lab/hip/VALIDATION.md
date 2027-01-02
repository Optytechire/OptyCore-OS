# Physical HIP validation

2027-01-01: AMD Radeon RX 9060 XT, device index 0, Windows AMD HIP runtime.

The code object was built from repository kernel source by GitHub Actions
ROCm 7.1.1 (gfx1200) in run 53203867910, job 164756955305.
Artifact SHA-256:
45422b169d91a2be011d1ffe50f24991c2f19f047cb3e72887d2fe5c9f9e4048.

The bytes were retrieved from the build log and verified against the CI
SHA-256 before loading. Local test_hip with that code object passed device
memory roundtrip, invalid-module handling and all 132 deterministic signed
input fixture vectors compared against the Python reference.
This tests actual two-layer integer inference on the physical Radeon, not
an emulated GPU. It does not establish full LLM support, optimization speed,
latency, thermals or the Linux runtime's GPU performance.

The subsequent persistent HIPNetwork implementation also passed 256/256
physical GPU vectors, while checking that its device allocation handles
remained unchanged between inference calls. The context releases its
allocations on close; callers must not use a closed context.

## 2027-01-01: trained token model and physical allocation

The 16-token smoothed bigram from chip_model/train_rom.py was trained locally
and compiled into a one-layer INT8 score network. The trusted gfx1200 HIP
code object ran all 16 possible input tokens on AMD Radeon RX 9060 XT.
GPU logits matched the CPU integer reference 16/16 and resident weight
buffer handles stayed unchanged. Host greedy selection generated:
`<bos> optycore runs local models <eos>`. This is a trained tiny model,
not a Transformer and not native-kernel GPU execution.

A separate physical HIP allocation test allocated and copied the entire
64 MiB (67,108,864-byte) buffer to the GPU and back, with SHA256 equality:
`281e519df3077b557c6b03f5da83c4e8d397219259615dd7c3308f89cae8f2a6`.
hipMemGetInfo observed total 17,095,983,104 bytes; free before
16,943,874,048; after allocation 16,876,765,184; after release
16,930,504,704 bytes. The -64 MiB allocation delta was verified; driver
overhead or concurrent activity can explain the residual difference.
The host HIP driver manages memory and transfer; this is not bare-metal
VRAM or IOMMU validation.

Reproduction:
```powershell
$env:PYTHONPATH="src"
$root="$env:LOCALAPPDATA\Programs\Ollama\lib\ollama\rocm_v7_1"
python accelerator-lab/chip_model/hip_infer.py --module accelerator-lab/build/dense-gfx1200.hsaco --dll-dir "$root" --device 0
python accelerator-lab/hip/vram_roundtrip.py --dll-dir "$root" --device 0 --mib 64
```
