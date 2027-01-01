# OptyCore AI Accelerator Lab

Experimental compiler and fixed-model silicon research inside OptyCore OS.
This is deliberately independent of the installed runtime and does not change
the current Desktop/Server packages.

## What works in the first prototype

* Compile a small, predefined dense layer from JSON to symmetric signed int8
  weights and int32 biases, with explicit scale metadata and overflow checks.
* Run bit-exact integer reference inference using the resulting manifest.
* Emit synthesizable-intended SystemVerilog with constant weights in the
  circuit, rather than a weight-memory interface.
* An exhaustive RTL testbench for the supplied two-input fixture.

The fixture is synthetic and not a trained LLM. No GPU backend, complete
transformer, NPU backend, measured hardware speedup or manufactured board exists
in this lab yet. Generated RTL requires simulation and synthesis validation.

## Run locally (Python 3.12+, no third-party Python dependencies)

From this directory:

```sh
python -m unittest -v
python compiler.py examples/dense.json --out build
# Optional, with Icarus Verilog installed:
iverilog -g2012 -s tb_fixed_dense -o build/tb build/fixed_dense.sv rtl/tb_fixed_dense.sv
vvp build/tb
```

Protocol: pack signed activation i into x[8*i +: 8]; read signed accumulator j
from y[32*j +: 32]. Dequantize with manifest output_scale. Output is combinational;
there is no clock, DMA or ready/valid interface yet. The known fixture has
65536 possible int8 input pairs tested by the RTL bench.

See [hardware roadmap](hardware/ARCHITECTURE.md).
