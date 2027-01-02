# OptyCore Token Fabric — AI-first accelerator architecture v0.1
Original research concept, not a fabricated processor.

## Architecture
- Token dispatch plane: agent/model/context-tagged queues, per-context
  scheduling and future prefill/decode separation.
- Compute plane: proposed matrix and vector lanes optimized for block
  quantization, attention, rotary positional encoding and sampling. Existing
  ROM token model is a separate tiny hardware example. Tensor lanes aren't
  implemented in this fabric yet.
- Memory plane: line-interleaved bank requests, future tiled DMA with
  local SRAM, shared immutable weight cache, per-agent KV pages, admission
  control and memory-bandwidth accounting. External memory interface will
  depend on the selected FPGA/SoC or ASIC memory controller.
- Communications plane: request/response tags for agent and model;
  future hardware queues, mailbox/IPC, configurable permissions, and
  deadlock-safe routing. No actual inter-model semantic communication yet.

## First implemented RTL
Four agent ingress ports and two bank channels; 64-byte address bit 6
selects a bank. Round-robin contention arbitration per bank, one outstanding
request per agent/bank, independently backpressured bank issues and responses,
model ID and request tag carried back unchanged. The channels currently
transport read-shaped requests, 32-bit addresses and 32-bit response data
for simulation, not production memory traffic. No cross-agent memory isolation
or address-translation enforcement yet: add validated requester contexts
and permission enforcement before any real hardware DMA.

## Roadmap / acceptance
1. Functional fabric: simulation parity and synthesis.
2. Context queues and isolation: tagged credits, per-agent address limits,
   deny invalid accesses, formal verification and adversarial backpressure.
3. Quantized tensor lane: bit-exact Q4/Q8 matvec, tile reuse, compare against
   native OptyCore.
4. KV/SRAM/cache hierarchy: trace-driven memory scheduler and capacity tests,
   measure traffic reduction and token latency.
5. FPGA prototype: technology constraints, placement/routing and timing,
   memory controller, programming and on-board validation.
6. Physical design: only after stable RTL and verified process/IP availability.
   No transistor layout, fabrication, bandwidth, frequency, TOPS or token/s
   claim at this stage.

## v0.2
The isolation wrapper binds each agent port to a trusted static model ID,
enable flag, base and exclusive limit. Rejects cross-context, disabled,
misaligned and out-of-range 4-byte reads before they enter the memory fabric.
Denied responses preserve tags and support backpressure. No protected
configuration bus, dynamic page table or actual memory controller yet.
A separate scalar quantized dot unit accumulates 32 signed INT4/INT8 weights
times INT8 activations in INT32. Exact reference vectors, input/output
backpressure and generic synthesis are checked. No FP16 block scale,
full tensor engine, or physical performance claim yet.
