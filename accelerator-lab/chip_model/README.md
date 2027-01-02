# OptyCore fixed model on-chip — FPGA proof of concept

An original 16-token bigram model learned from a small explicit corpus.
The training script exports 256 learned 8-bit scores as a ROM initialization
file. The hardware requests one input token, scans the 16 candidate
scores, returns the maximum with a deterministic tie break and supports
output backpressure. No CPU or external model fetch is required for a
transition. This toy model is not a general language assistant or LLM.

The workflow generates the ROM, tests every input token against training
reference output, and synthesizes generic logic with Yosys. A future target
FPGA flow must prove the ROM is included in the device-specific bitstream,
perform timing/placement, and program verified hardware. No FPGA, AMD GPU,
NVIDIA GPU or ASIC has been fabricated or programmed here.

FPGA configuration is a practical design for weights stored on chip; soldered
GPU/APU chips do not provide an arbitrary writable LLM-weight ROM. Large
models require sufficient external or integrated nonvolatile storage and
runtime memory, unless a specialized ASIC is designed around fixed weights.
