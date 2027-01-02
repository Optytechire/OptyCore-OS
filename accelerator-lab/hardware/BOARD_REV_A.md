# OptyCore Silicon A0 - custom PCIe accelerator, engineering specification

Status: architecture/pre-schematic. No manufacturing files or purchase authorization.

## Provisional validation platform

AMD/Xilinx AC701 (Artix-7 XC7A200T-2FBG676C) is a documented reference
platform with PCIe Gen2 x4 capability, DDR3 SODIMM and USB JTAG. See AMD
UG952, version 1.4, pages 7 and 38:
https://docs.amd.com/api/khub/documents/9uY8E5K7FZWRB1nL_I4sRg/content

The evaluation board is not our custom PCB. Availability, actual device
fit, tool licensing and measured timing are not yet verified.

## Rev A functional blocks

| Block | Preliminary design requirement | Validation gate |
|---|---|---|
| PCIe | Gen2 x4 host endpoint, BAR-backed AXI4-Lite control | enumerate on dev kit, verify reset/link and BAR sizing |
| FPGA | Artix-7 architecture, part reference above | vendor implementation and worst-case timing |
| Fixed model | network RTL, optional future tiled MAC engine | compare all vectors with CPU |
| Model storage | configuration flash; external memory optional for larger models | verified bitstream size, update and recovery |
| Power | independent rails and sequencing per chosen FPGA/reference design | regulator sizing, power tree and transient analysis |
| Thermal | heatsink and sensor monitoring if required | characterized power and temperature under load |
| Debug | JTAG, UART, status LEDs, test points | programming/recovery validation |
| Mechanical | PCIe form factor, bracket and cooling clearance | enclosure and connector review |

```text
PCIe edge -> FPGA PCIe endpoint/vendor bridge -> AXI4-Lite
                |                 |                 |
           refclk/reset      clock/reset CDC   axi_lite_bridge
                                                    |
                                               fixture_mmio
                                                    |
                                               fixed_network
```

The new AXI4-Lite bridge supports independent AW/W arrival, backpressure,
aligned 32-bit reads and full-strobe writes within the 256-byte local aperture.
It rejects out-of-range or misaligned addresses and partial writes. It is
single-clock and allows one transaction at a time; it does not implement PCIe
configuration space, DMA, interrupts, CDC, AXI bursts or byte-enable writes.
A vendor IP endpoint and appropriate AXI interconnect are required.

## Before schematic/PCB

Freeze target part and package after implementation, verify every power rail
and connector pin against vendor documentation, select qualified components,
review reference clock and PCIe routing, define layer stackup and impedance with
fabricator, and perform ERC/DRC, SI/PI, thermal and mechanical review. No BOM
part numbers or footprints are yet approved. The A0 design must not be sent for
fabrication until these gates pass.
