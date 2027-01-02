# OptyCore Silicon A2 - active unified-memory accelerator

This is the active main-board target, superseding all Artix-7/DDR3 and
Kintex/DDR4 studies. It uses the AMD Versal AI Edge Series Gen 2
XC2VE3858-2MSESSVA2112 (SSVA2112) with dedicated AI Engines, CPU,
real-time processing and programmable logic.

The architecture requires one shared physical LPDDR5X memory pool on
the SoC, accessible through NoC2 and appropriate AIE/PL DMA paths.
The verified VEK385 reference has five 32-bit LPDDR5X interfaces with
five 4 GiB parts (Micron MT62F1G32D2DS-023 WT:C), totaling 20 GiB
and 160 data bits. Its 8533 Mb/s component rating implies a theoretical
170.66 GB/s aggregate raw rate, not a measured sustained bandwidth.
The public reference supports PCIe Gen5 x4 or Gen4/Gen3 x8.

Unified memory means one common backing pool, not that every master is
cache coherent or that host RAM behind PCIe is the same memory.
The runtime must coordinate DMA ownership, barriers, IOMMU mappings,
cache maintenance, and device-specific buffer transfer. The host can
offload data to the card via PCIe, but that is not claimed to be
transparent host/accelerator coherent memory. The allocation accounting
module reserves system, model, KV and workspace bytes once; it is not a
memory driver and no physical A2 test has been performed.

LPDDR6 is a future option, not an electrical selection: there is no
verified LPDDR6 controller on the selected device. The NoC2 integrated
controller documentation lists DDR5/LPDDR5/LPDDR5X.

The generated KiCad floorplan is a block-placement study with five
memory-channel zones, FPGA, PMIC and PCIe regions. No copper, pad
coordinates, manufacturing outline, stackup or Gerbers are released.
The selected power rails use the UG1712 reference ratings, not
calculated custom load; high-current AIE and programmable-logic
regulators demand a new power and cooling design. Do not copy A0
footprints, regulator settings or pin assignments into A2.

Next gates:
- Obtain official VEK385 XDC, package pinout, schematic, BOM and DRAM data.
- Audit all 2112 package balls, memory channel mappings, boot and PCIe.
- Specify the actual power profile, power input and thermal design.
- Build the NoC2/LPDDR5X controller and AIE/PL DMA design in vendor tools.
- Validate a shared allocation across CPU and AIE/PL via ownership and fences.
- Produce and review full electrical schematics, stackup, routing and ERC/DRC.

Sources: see active_target.json; AMD UG1712, PG406, PG456 and AM026.
