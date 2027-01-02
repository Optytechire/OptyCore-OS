# High-capacity unified-memory platform selection

The A2 Versal 2VE3858/20 GiB reference remains the active architecture until
a new platform is selected. PG456 supports DDR5 component/RDIMM and LPDDR5X
interfaces, but no specific 128/196 GiB Versal design has been qualified.
Do not treat the 20 GiB VEK385 board's memory wiring as scalable by
substitution alone. 196 GiB is not the documented capacity of the
following candidate platforms.

## AMD Ryzen AI Max+ PRO 495 (192 GB)

AMD's Ryzen AI Halo reference has 192 GB LPDDR5X, 256-bit at 8533 MT/s,
273 GB/s bandwidth, 16 Zen 5 cores, Radeon 8065S (40 CUs), XDNA 2 NPU.
AMD states up to 160 GB VRAM allocation for the PRO 400 platform.
ROCm lists gfx1151. This is a standalone x86 workstation platform, not a
drop-in PCIe accelerator. A custom motherboard requires the OEM
platform design guide, approved memory topology, package pin mapping,
firmware and power delivery data; these have not been obtained.

https://www.amd.com/en/products/processors/desktops/ryzen/ryzen-ai-halo/ryzen-ai-max-plus-pro-495.html
https://www.amd.com/en/blogs/2026/amd-powers-next-generation-agent-computers-with-new-ryzen-ai-hal.html
https://rocmdocs.amd.com/en/develop/reference/gpu-specs.html

## NVIDIA GB10 (128 GB)

DGX Spark reference: 128 GB LPDDR5X unified system memory, 256-bit,
273 GB/s. Arm CPU and Blackwell GPU. It is a standalone platform; a
bare-chip custom board needs OEM design documentation. CUDA backend is
a future platform target, not a verified OptyCore implementation.

https://docs.nvidia.com/dgx/dgx-spark/hardware.html

## NVIDIA Jetson T5000 (128 GB)

The P3834 system-on-module offers Blackwell and a 14-core Arm CPU,
128 GB LPDDR5X, 256-bit, 273 GB/s and a 40-130 W module power range.
The P4071 carrier reference and module customization documentation
make a custom carrier a better-defined initial PCB option, not a
custom bare-SoC board. The 100 x 87 mm module body is represented in
thor_carrier_floorplan.kicad_pcb. Connector, mounting holes, complete
electrical schematics, power circuits, copper and fabrication files
remain unqualified. Obtain the official module design guide, pinmux
spreadsheet, mechanical drawings and reference carrier files before
assigning the 699 interface pins.

https://www.nvidia.com/en-gb/autonomous-machines/embedded-systems/jetson-thor/
https://docs.nvidia.com/jetson/archives/r39.2.2/DeveloperGuide/HR/JetsonModuleAdaptationAndBringUp/JetsonThorAdaptationBringUp.html
https://developer.nvidia.com/embedded/downloads/

## Software validation

New reference profiles distinguish physical pool capacity from the
accelerator-accessible limit. Tests check 128/192 GiB estimates,
the 160 GiB AMD accelerator allocation limit, observed device-memory
limits, and rejection of an unsupported 196 GiB reference profile.
The existing GPT-OSS 20B weight file (12,109,565,632 bytes) was used
in a planning-only regression with specified 8 GiB OS, 2 GiB KV and
4 GiB workspace reserves: estimated total 25.28 GiB, remaining 166.72
GiB in the 192 GiB scenario and 102.72 GiB in each 128 GiB scenario.
These are simulated accounting results, not measured allocations
or physical inference on the candidate devices.
