"""OptyCore Silicon A2 active SoC/LPDDR5X architecture, not manufacturing data."""
import json
from pathlib import Path

TARGET={
 "revision":"A2","status":"architecture_review","device":"XC2VE3858-2MSESSVA2112",
 "family":"AMD Versal AI Edge Series Gen 2","package":"SSVA2112",
 "reference":"AMD VEK385 UG1712",
 "memory":{"type":"LPDDR5X","memory_model":"unified","separate_vram":False,"topology":"SoC shared physical memory via NoC2",
   "component":"MT62F1G32D2DS-023 WT:C","components":5,"component_capacity_gib":4,
   "pool_capacity_gib":20,"width_bits":160,"reference_rate_mbps":8533,
   "channels":[{"index":i+1,"banks":b,"width_bits":32,"capacity_gib":4}
      for i,b in enumerate([[700,701,702],[703,704,705],[707,708,709],[710,711,712],[713,714,715]])],
   "reference_impedance_ohm":40,"host_memory_coherence_claimed":False,
   "lpddr6_status":"future only; controller compatibility not verified"},
 "pcie":{"reference_modes":["Gen5 x4","Gen4 x8","Gen3 x8"],"host_dma_required":True},
 "compute":{"cpu":"Arm Cortex-A78","real_time":"Arm Cortex-R52",
     "ai":"AI Engines","programmable_logic":True,"noc":"NoC2"},
 "pinout_audited":False,"routed":False,"manufacturing_ready":False,
 "retired":["A0 Artix-7/DDR3","A1 Kintex UltraScale+/DDR4 concept"]
}
# Reference maximum current ratings are for the evaluation board, NOT estimates
# of the proposed custom board's actual load or PCIe slot power budget.
POWER=[
 ("VCC_FPD",.88,24),("VCC_LPD",.88,6),("VCCAUX_LPD",1.5,2),
 ("VCC_SOC_IO",.8,30),("VCCAUX",1.5,5),("VCC_MMD",.8,6),
 ("VCCO_7xx_LP5",1.0,10),("VCCINT",.8,90),("VCC_RAM",.8,2),
 ("GTYP_AVCC",.92,4),("GTYP_AVCCAUX",1.5,.5),("GTYP_AVTT",1.2,4),
 ("VCC_AIE",.8,90),("LP5_VDDH_1V05",1.05,5),("LP5_VDDQ_0V5",.5,.5)]
SOURCES={
 "memory":"https://docs.amd.com/r/en-US/ug1712-vek385-eval-bd/LPDDR5X-Component-Memory",
 "device":"https://docs.amd.com/r/en-US/ug1712-vek385-eval-bd/Versal-Device",
 "power":"https://docs.amd.com/r/en-US/ug1712-vek385-eval-bd/Board-Power-System",
 "noc":"https://www.amd.com/en/products/adaptive-socs-and-fpgas/intellectual-property/noc2.html",
 "coherence":"https://docs.amd.com/r/en-US/am026-versal-ai-edge-prime-gen2-trm/System-Memory-Coherent-Route",
 "pcie":"https://www.amd.com/content/dam/amd/en/documents/products/adaptive-socs-and-fpgas/boards-kits/product-briefs/vek385-evaluation-kit-product-brief.pdf"}
def validate():
    m=TARGET["memory"]
    if m["pool_capacity_gib"]!=sum(c["capacity_gib"] for c in m["channels"]):raise ValueError("capacity mismatch")
    if m["width_bits"]!=sum(c["width_bits"] for c in m["channels"]):raise ValueError("width mismatch")
    banks=[b for c in m["channels"] for b in c["banks"]]
    if len(set(banks))!=15:raise ValueError("bank overlap")
    if TARGET["manufacturing_ready"] or TARGET["pinout_audited"]:raise ValueError("unverified release")
    return True

def generate(out):
    validate();out=Path(out);out.mkdir(parents=True,exist_ok=True)
    (out/"active_target.json").write_text(json.dumps(dict(TARGET,sources=SOURCES),indent=2)+"\n",encoding="utf-8")
    (out/"a2_power_reference.json").write_text(json.dumps({"reference":"UG1712 Table 1, selected rails only",
      "input_reference_v":12,"rails":[{"net":n,"volts":v,"reference_max_a":a,"custom_required_a":None} for n,v,a in POWER],
      "sequencing_validated":False,"power_tree_complete":False},indent=2)+"\n",encoding="utf-8")
    # Block floorplan intentionally uses fabrication-layer annotations only.
    # No footprints, copper or real outline until official package data and XDC are audited.
    lines=['(kicad_pcb (version 20240108) (generator "pcbnew") (general (thickness 1.6)) (paper "A4")',
      '(layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user) (49 "F.Fab" user))',
      '(setup (pad_to_mask_clearance 0))']
    def block(x,y,w,h,label):
        lines.append(f'(gr_rect (start {x} {y}) (end {x+w} {y+h}) (stroke (width 0.15) (type default)) (fill none) (layer "F.Fab"))')
        lines.append(f'(gr_text "{label}" (at {x+w/2} {y+h/2}) (layer "F.Fab") (effects (font (size 1.5 1.5) (thickness 0.15))))')
    block(50,40,50,45,"Versal 2VE3858 - package TBD")
    for x,y,i in [(22,40,1),(22,63,2),(108,40,3),(108,63,4),(60,14,5)]:
        block(x,y,20,16,f"LPDDR5X CH{i}")
    block(12,10,35,18,"Power + PMIC study")
    block(48,96,55,14,"PCIe x8 keepout study")
    lines.append('(gr_text "A2 CONCEPT ONLY / NO COPPER OR FABRICATION OUTLINE" (at 75 119) (layer "F.Fab") (effects (font (size 1.5 1.5) (thickness 0.15))))')
    lines.append(")")
    (out/"a2_floorplan.kicad_pcb").write_text("\n".join(lines)+"\n",encoding="utf-8")
    return TARGET

if __name__=="__main__":
    import sys
    generate(sys.argv[1])

