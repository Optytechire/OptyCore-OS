"""Hardware platform selection study. Does not change the active A2 SoC."""
import json
from pathlib import Path
from optycore.platform_memory import PROFILES

CANDIDATES={
 "status":"pending_platform_selection","requested_capacity_gib":[128,196],
 "verified_reference_options_gib":[128,192],
 "active_revision_unchanged":True,
 "profiles":PROFILES,
 "thor_carrier":{"module":"P3834 Jetson T5000","reference_carrier":"P4071",
    "module_dimensions_mm":[100,87],"module_pins":699,"reference_power_modes_w":[40,130],
    "required_files":["official module pinout","carrier design files","connector and mechanical drawings","power sequencing guide","pinmux spreadsheet"],
    "source":"https://docs.nvidia.com/jetson/archives/r39.2.2/DeveloperGuide/HR/JetsonModuleAdaptationAndBringUp/JetsonThorAdaptationBringUp.html"},
 "ryzen_board":{"required_files":["AMD OEM platform design guide","processor package pinout",
    "approved LPDDR5X topology and parts","power delivery and firmware requirements"],
    "gpu_limit_gib":160,"public_reference_capacity_gib":192},
 "versal_expansion":{"status":"unqualified","note":"PG456 supports DDR5 RDIMM and LPDDR5X, but a specific 128/196 GiB package configuration has not been validated; no board redesign claimed."},
 "manufacturing_ready":False
}
def generate(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    (out/"platform_candidates.json").write_text(json.dumps(CANDIDATES,indent=2)+"\n",encoding="utf-8")
    # Real module body dimensions only; other regions are conceptual, not footprint geometry.
    p=['(kicad_pcb (version 20240108) (generator "pcbnew") (general (thickness 1.6)) (paper "A4")',
       '(layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user) (49 "F.Fab" user))',
       '(setup (pad_to_mask_clearance 0))']
    def block(x,y,w,h,label):
        p.append(f'(gr_rect (start {x} {y}) (end {x+w} {y+h}) (stroke (width 0.15) (type default)) (fill none) (layer "F.Fab"))')
        p.append(f'(gr_text "{label}" (at {x+w/2} {y+h/2}) (layer "F.Fab") (effects (font (size 1.4 1.4) (thickness 0.15))))')
    block(35,25,100,87,"T5000 P3834 - 100 x 87 mm module body")
    block(5,25,22,30,"Power study")
    block(142,25,38,25,"Network I/O study")
    block(142,62,38,25,"NVMe study")
    block(35,120,100,12,"Connector + mounting geometry TBD")
    p.append('(gr_text "THOR CARRIER OPTION - NO CONNECTOR PADS / NO FABRICATION" (at 90 140) (layer "F.Fab") (effects (font (size 1.5 1.5) (thickness 0.15))))')
    p.append(')')
    (out/"thor_carrier_floorplan.kicad_pcb").write_text("\n".join(p)+"\n",encoding="utf-8")
if __name__=="__main__":
    import sys
    generate(sys.argv[1])
