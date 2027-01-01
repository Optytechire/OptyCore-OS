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
