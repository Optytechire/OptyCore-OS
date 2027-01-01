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

The fixture is synthetic and not a trained LLM. No verified physical GPU acceleration, complete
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

## Second milestone: multi-layer models and OptyCore runtime

The network compiler adds up to eight connected dense layers (256 inputs or
outputs per layer), intermediate INT8 requantization and optional ReLU.
Final outputs are signed INT32 accumulators with an explicit scale.
From the repository root, on Linux:

```sh
export PYTHONPATH="$PWD/src"
cd accelerator-lab
python3 -m unittest -v
python3 network.py examples/network.json --out build --vectors
python3 -m optycore.accelerator build/network.json 4 -4
iverilog -g2012 -s tb_network -o build/tb_network build/network.sv rtl/stream_wrapper.sv rtl/tb_network.sv
vvp build/tb_network
iverilog -g2012 -s tb_mmio -o build/tb_mmio build/network.sv rtl/fixture_mmio.sv rtl/tb_mmio.sv
vvp build/tb_mmio
```

The runtime validates manifest shape, integer ranges and accumulator bounds;
it does not execute arbitrary model code. The default backend is explicitly
`cpu-reference`, not GPU or FPGA acceleration. The generated network is
combinational with a one-entry clocked output wrapper (ready/valid and
backpressure). It is not a timing-closed or PCIe-connected accelerator.
The testbench compares 65,536 packed input vectors with their Python reference
outputs, including backpressure checks. No full LLM is supported yet.
The [register map](hardware/REGISTER_MAP.md) defines a tested logical
host interface for the fixture. It is not physical PCIe or DMA.

## Third milestone: ONNX import and synthesis

The optional importer accepts single-input/output ONNX float32 models with
fixed batch size 1, a sequential chain of Gemm operators and optional
intermediate ReLU (opsets 13-21). It does not import arbitrary ONNX graphs,
transformers, external tensors, dynamic shapes, or final ReLU. Supply one
positive activation scale per Gemm based on representative calibration data.
The model must fit the current small-network limits; no quantization-accuracy
guarantee is provided. Calibration derives scales from a supplied dataset.

```sh
python3 -m pip install -r requirements-onnx.txt
python3 onnx_import.py /path/to/model.onnx --scales 0.125 0.0625 --out build/imported
python3 -m optycore.accelerator build/imported/network.json 4 -4
```

The example assumes a compatible two-input/two-Gemm model and uses illustrative
scales. Alternatively supply a representative calibration dataset, as JSON
input vectors (1-1024):

```sh
python3 onnx_import.py /path/to/model.onnx --calibration examples/calibration.json --out build/imported
```

The compiler derives symmetric activation scales and writes a report of absolute
quantization error on those same input vectors. This is not a held-out
accuracy benchmark. Use actual representative model inputs rather than the
synthetic two-dimensional example for real work. The core runtime has no ONNX dependency. The tests construct their own
small ONNX fixture and compare against ONNX floating-point reference inference.

Generate the standard network fixture before synthesis; the MMIO wrapper is
specific to its two-input/two-output interface:

```sh
python3 network.py examples/network.json --out build
yosys -s hardware/synth_xc7.ys
python3 hardware/synthesis_report.py build/fixture_mmio_xc7.json --out build/synthesis_summary.json
```

Yosys maps the design to Xilinx 7 Series primitives and reports leaf cell counts.
This is not placement, routing, timing closure, a physical device or a bitstream.

Protocol: pack signed activation i into x[8*i +: 8]; read signed accumulator j
from y[32*j +: 32]. Dequantize with manifest output_scale. The core is
combinational; the separate stream wrapper adds ready/valid and a clocked
output register. Neither has a physical DMA interface.

See [hardware roadmap](hardware/ARCHITECTURE.md).

## Fourth milestone: AMD OpenCL and PCIe control bridge

Optional OpenCL backend keeps validated INT8 weights in device buffers, executes
dense accumulation and intermediate requantization as GPU kernels, and returns
raw signed INT32 results. Install an AMD-compatible OpenCL ICD/driver separately
and use an isolated Python environment:

```sh
python3 -m pip install -r requirements-opencl.txt
python3 -m optycore accelerator-run build/network.json 4 -4 --backend amd-opencl
OPTYCORE_TEST_OPENCL=amd-opencl python3 -m unittest -v test_opencl
```

The AMD backend selects only available AMD GPU devices (vendor ID 0x1002).
No matching device causes an error, never a silent CPU fallback. CI uses a POCL
CPU device explicitly as `opencl-reference` and compares its OpenCL results
with the Python reference. Physical Radeon and performance testing remain
separate gates. The implementation is OpenCL, not ROCm/HIP.

The [Rev A board specification](hardware/BOARD_REV_A.md) defines a provisional
reference board and engineering gates. An AXI4-Lite bridge adapts the registers
to a prospective vendor PCIe endpoint:

```sh
iverilog -g2012 -s tb_axi_lite -o build/tb_axi_lite build/network.sv rtl/fixture_mmio.sv rtl/axi_lite_bridge.sv rtl/tb_axi_lite.sv
vvp build/tb_axi_lite
```

No PCB schematic, vendor endpoint IP, physical timing, or board manufacture
is certified.

### Physical AMD kernel diagnostic and AXI mapping

On 2027-01-01, the native Windows OpenCL loader test executed the shipped kernel
on an AMD GPU reported by its driver as `gfx1200`: 132 of 132 vectors matched
the Python reference. This verifies the kernel on that device, not the full
PyOpenCL Linux backend or speed. The diagnostic uses the installed driver,
does not require pyopencl, and does not change driver configuration:

```powershell
$env:PYTHONPATH = "../src"
python probe_native_opencl.py
```

The PyOpenCL integration is tested separately using POCL CPU in CI. The optional
AXI bridge synthesis target is `yosys -s hardware/synth_axi_xc7.ys` (architecture
resource mapping only).

## Fifth milestone: native HIP and debug PCB

The optional HIP backend uses the installed AMD HIP runtime via ctypes, with no
implicit CPU fallback. On 2027-01-01 a real Windows RX 9060 XT passed a HIP
host-to-device and device-to-host memory roundtrip. This is not a GPU inference
test. Compile the trusted kernel for your actual target (gfx1200 example):

```sh
hipcc --genco --offload-arch=gfx1200 hip/dense.hip -o build/dense-gfx1200.hsaco
python3 -m optycore accelerator-run build/network.json 4 -4 --backend amd-hip --hip-module build/dense-gfx1200.hsaco
OPTYCORE_HIP_MODULE=build/dense-gfx1200.hsaco python3 -m unittest -v test_hip
```

Only load a trusted code object built from reviewed source. The build job uses
AMD ROCm 7.1.1 and does not have a GPU.
The [debug adapter](hardware/pcb/README.md) contains an actual passive routed
KiCad schematic and PCB. The separate main floorplan contains no manufacturing
outline, FPGA footprint or routed PCIe nets. The main accelerator is not ready
for fabrication.

## Sixth milestone: physical HIP inference and main-card PCIe schematic

The CI-built gfx1200 module has been executed on the physical RX 9060 XT.
132/132 one-shot vectors and 256/256 resident-session vectors matched the
Python CPU reference. See [validation evidence](hip/VALIDATION.md).
HIPNetwork retains the weights and layer buffers on the GPU between calls;
use it as a single-caller context manager. No performance claim is made.

The main-board [engineering draft](hardware/pcb/MAIN_A0_DESIGN.md) adds an
electrical PCIe signal slice, a source-referenced pin map and provisional
main-card capacitor placement. It is not a full FPGA/package or edge
connector pinout, finished power circuit, routed PCIe PCB or manufacturing
release. KiCad checks the schematic and the exported netlist against the
documented mapping; only the separate debug adapter is routed.
