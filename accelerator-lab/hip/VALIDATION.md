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
