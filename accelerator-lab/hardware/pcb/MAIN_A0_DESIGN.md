# Main PCIe card A0 - electrical design status

This is the main-card engineering draft. No full schematic, routed main PCB,
Gerbers, stack-up or production BOM is released.

## Completed reference slice

The KiCad main_pcie_slice.kicad_sch contains the FPGA Quad 216 and PCIe
edge signal subset (four TX lanes, four RX lanes, one differential clock).
The reference BGA ball and connector pad names are factual pin mapping from
AMD UG952 v1.4, table 1-12, pages 36-38:
https://docs.amd.com/api/khub/documents/9uY8E5K7FZWRB1nL_I4sRg/content

TX and reference-clock conductors have distinct net names on both sides
of individual AC coupling placeholders; RX conductors pass directly to the
reference FPGA input. The reference clock value is documented as 10 nF
in Figure 1-20; all TX capacitor values and selected physical parts remain
TBD. The schematic symbols are partial functional pin blocks rather than
the full device/connector symbols and capacitor footprint association.

main_a0_placement.kicad_pcb adds provisional 0402 capacitor-pad placement
with matching signal net names. The pad geometry is a study only. No
connector fingers, BGA escape, copper traces, stack-up or real board
outline are released. Main-card DRC cannot yet be a passing release gate.

## Power and sequencing plan

main_power_rails.json records nominal rails from the same reference
platform's power diagram (Figure 1-42) and configuration-bank table (1-3).
It is a requirements sheet, not a power regulator schematic; current,
I/O-bank mapping, rail tolerance, power-good/reset behavior, startup
sequence, regulator compensation and thermals remain unverified. Do not
copy evaluation-card power ratings as the custom card's measured load.

## Remaining electrical sheets and PCB gates

| Sheet | Inputs / outputs | Unresolved before routing |
|---|---|---|
| Power entry | 12 V input, protected rails | power source and connector, fuse, inrush and sequencing, bypass network |
| FPGA | all package power/ground, banks, GTP | official complete FBG676 pin list, device constraints, VCCO map, BGA escape |
| PCIe | GTP lanes, refclock, PERST, presence/sideband | full edge connector footprint, reset level, coupling, reference clock, endpoint implementation |
| Config | mode straps, PROGRAM, DONE, INIT, QSPI | approved flash part and VCCO, programming/boot review |
| Debug | eight logical signals | exact pin assignment and voltage compatibility with debug adapter |
| Memory | optional external model/activation storage | choose memory part and controller, topology, termination |
| Thermal | FPGA junction monitoring, cooling | measured power and heat transfer |

Use the separately validated debug adapter only after matching voltages and
pin direction to the eventual FPGA. Neither the placement study nor the
reference signal map is an approved PCB; a full vendor pinout review,
electrical/ERC, signal/power-integrity, layout/DRC and physical review are
mandatory. No manufacturing order is requested.

## Package review extension

The official-package audit now additionally generates
main_package_connections.csv, main_package_report.json and
main_a0_bga_review.kicad_pcb. The full 26x26 FBG676 ball matrix uses
1 mm pitch and a 27 mm body (AMD UG475, package specification).
All 676 ball identities must match the vendor matrix exactly. The PCB
assigns the 18 audited PCIe signal balls; other pads remain unconnected.
The power inventory preserves distinct vendor supply groups without
assuming they may share a rail. Pad diameter is a provisional 0.5 mm;
land-pattern, solder mask, paste, stack-up and assembly review remain
required. Neither the PCB nor the power inventory is a released schematic
or manufacturing design. No Edge.Cuts, traces or Gerbers are generated.

Reference: https://docs.amd.com/api/khub/documents/kHyYQ6XzXnQwR2O~gaV~MQ/content

The generated main_power_pin_review.kicad_sch groups recognized vendor supply balls into review fragments of U1; it is not a regulator circuit or a netlist for fabrication.

## DDR3 and power review extension

The selected prototype memory topology is a 64-bit DDR3 SODIMM, based on the
AC701 reference (UG952 table 1-4), not a final memory-capacity selection.
The generated DDR3 sheet and CSV connect 122 reference signals, with
eight DQ/DM/DQS byte groups, address, bank, command, control and clock.
The package audit requires each mapped ball to be an I/O in bank 33, 34 or 35.
The BGA review PCB assigns those 122 DDR3 nets in addition to the 18 PCIe
nets. The SODIMM physical connector, its non-signal contacts and board
termination network are not yet released.

main_power_candidates.json records nine reference regulator candidates and
bank voltages from UG952 Tables 1-3, 1-31 and 1-32. The stated current
ratings are reference regulator ratings, not calculated custom-card loads.
main_ddr_vtt_review.kicad_sch is the TPS51200 0.75 V termination review
circuit based on TI TPS51200 Fig. 7-6. Actual enable sequence, thermal pad
number, load, regulator component selection and layout are unqualified.

main_routing_requirements.json partitions nets into routing groups and
explicitly leaves stackup, via geometry and controlled impedance geometry
unresolved. See AMD UG586:
https://docs.amd.com/r/en-US/ug586_7Series_MIS/General-Memory-Routing-Guidelines

No copper routing or production Gerbers are claimed. The main release
requires an exact connector part and pin assignment, MIG constraints,
power estimates for the actual FPGA bitstream, SI/PI and a fabrication
stackup, followed by ERC/DRC and physical review.

