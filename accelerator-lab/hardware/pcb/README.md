# Debug Adapter A0 - passive board, not the PCIe card

First actual routed hardware subassembly: two generic 1x8 2.54 mm through-hole
headers and eight straight point-to-point traces. Intended only for an
engineer-defined, matching-voltage FPGA debug fixture. The pinout is proprietary
to this experiment, not ARM JTAG, USB, PCIe or another standard connector.
VTREF_SENSE is a passive reference conductor, never a supply; there is no
power conversion, buffering, ESD protection or level shifting.

The KiCad schematic and 45 x 34 mm two-layer PCB are generated reproducibly by
`../generate_debug_adapter.py`. Do not connect or fabricate until the header
part, pinout, voltage limits and board safety review are complete. No Gerbers
are released. The PCB is the low-speed adapter, not the main PCIe accelerator.

The main card remains in pre-schematic engineering. The selected reference
FPGA has a BGA package, and its real pinout, power tree, PCIe reference clock,
configuration, memory, stack-up and cooling must be reviewed before routing.
`main_floorplan.kicad_pcb` is a provisional component-zone study on the
F.Fab layer only. It deliberately has no Edge.Cuts outline, footprints, nets,
PCIe contact fingers or traces, and must never be treated as a manufacturable file.

The [main electrical design status](MAIN_A0_DESIGN.md) adds the PCIe slice
and provisional capacitor placement, with reference rail requirements and
explicit remaining release gates.
