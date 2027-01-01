# OptyCore Silicon: pre-design proposal

## Scope and architecture

Start with a reconfigurable FPGA evaluation platform. The prototype compiler
generates fixed weight logic for a tiny dense layer; model changes require
regenerating RTL and rebuilding the bitstream. This is not permanently burned
silicon. A future ASIC could freeze selected weights/operations after the
architecture is validated. Runtime-selectable models require memory and a
different datapath.

```text
OptyCore OS user-space runtime (future)
    -> versioned model manifest / device capability negotiation
    -> Linux driver + PCIe DMA (future)
    -> FPGA PCIe endpoint + control/status registers
    -> input buffer -> quantized compute -> output buffer
                           |
                    fixed weights in logic
```

## Acceptance gates

1. Reference model, signed arithmetic, overflow, deterministic builds.
2. RTL simulation against reference vectors; synthesis reports for LUTs,
   DSPs, timing and power. Add a clocked ready/valid wrapper before FPGA use.
3. Use a vendor-supported FPGA development board first. Measure exact outputs,
   latency, throughput, utilization and power against a CPU baseline.
4. Add PCIe BAR register specification, DMA descriptors, bounded transfers,
   reset/error handling and a least-privilege Linux host API.
5. Select FPGA, memory topology, PCIe generation/lane width and power budget
   using measured resource requirements; only then design a PCB schematic,
   stack-up, power sequencing, thermal solution and signal integrity.
6. ERC/DRC, board review, prototype bring-up under current limits, validation
   on actual hardware. Do not send concept documentation for manufacture.
7. Explore scaled tiled MAC arrays, attention, KV cache, normalization and
   licensed pretrained model import. ASIC feasibility follows validated FPGA
   results, physical design and fabrication partner review.

No FPGA part, PCB footprint, PCIe electrical schematic, BOM, fabrication
files or performance claim is approved at this stage.
The first integration target is the existing OptyCore user-space runtime:
backend capability detection, safe CPU fallback, and separately verified
GPU/FPGA execution. No kernel changes are required for the initial experiment.

## Streaming interface (second milestone)

The fixed network has a single-entry elastic output register. On a rising edge
with reset low, an input is accepted when `in_valid && in_ready`; an output is
consumed when `out_valid && out_ready`. If output is stalled, validity and data
remain stable, and the next input is blocked. Synchronous active-high reset
clears pending results. A producer must hold its input stable while blocked.
This only models the local compute boundary, not a PCIe electrical interface.
Before selecting a board, establish target clock and synthesis utilization;
the current fully combinational network may need pipeline or MAC-array
partitioning for larger models.

## Architecture-level FPGA synthesis (third milestone)

The reproducible Yosys script maps the fixture and its logical register
interface to Xilinx 7 Series primitives. This family is a provisional
engineering target to obtain resource counts, not a selected commercial
FPGA or approved PCB part. Mapping success does not establish a clock rate,
power consumption, device fit, physical timing, or board readiness.
The next evidence gate is a specific development kit with pin/clock
constraints, pipelined timing closure and measured inference.
