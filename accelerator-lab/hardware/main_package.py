"""Generate package placement and power-pin inventory from an audited AMD pinout.

UG475 FBG676: 26 x 26 matrix, 1 mm pitch, 27 mm package body.
The PCB pads are provisional, not approved for assembly or manufacturing.
"""
import csv
import json
import re
from collections import Counter
from pathlib import Path
from .main_ddr3 import DDR, route_group, generate as generate_ddr
from .main_power import generate as generate_power
from .main_pcie import LANES, endpoints, placement, uid, block_symbol, instance, wire_label, effect

ROWS=tuple("ABCDEFGHJKLMNPRTUVWY")+("AA","AB","AC","AD","AE","AF")
GRID={f"{r}{c}":(c-13.5,i-12.5) for i,r in enumerate(ROWS) for c in range(1,27)}


def power_group(name):
    name=name.upper()
    if name=="GND" or re.fullmatch(r"(?:MGT)?GND(?:ADC|_\d+)?",name):
        return name
    # Preserve distinct banks and analog rails; do not merge supplies.
    if re.fullmatch(r"(?:VCCINT|VCCBRAM|VCCAUX(?:_IO)?|VCCO|VCCADC|MGTAVCC|MGTAVTT|MGTVCCAUX)(?:_\d+)?",name):
        return name
    return ""



def power_schematic(pins):
    """Review sheet of vendor supply balls only: no power regulator connections."""
    items=[(ball,power_group(p["name"])) for ball,p in pins.items() if power_group(p["name"])]
    items.sort(key=lambda x:(x[1],x[0]))
    chunks=[items[i:i+24] for i in range(0,len(items),24)]
    sheet=uid("sheet")
    out=[f'(kicad_sch (version 20231120) (generator "eeschema") (uuid "{sheet}") (paper "A0") (lib_symbols']
    for i,chunk in enumerate(chunks):
        out+=block_symbol(f"SUPPLY_REVIEW_{i+1}","U",chunk)
    out.append(')')
    for i,chunk in enumerate(chunks):
        x=90+(i%8)*130
        y=40+(i//8)*95
        name=f"SUPPLY_REVIEW_{i+1}"
        ref=f"U{101+i}"
        out+=instance(name,ref,x,y,chunk)
        for j,(_,group) in enumerate(chunk):
            out+=wire_label(ref,j,x,y+2.54*j,group)
    out.append(f'(text "VENDOR POWER BALL REVIEW ONLY - U101+ are fragments of U1, not physical devices. No regulators." (at 20 15 0) {effect()} (uuid "{uid("power-warning")}"))')
    out.append(')')
    return "\n".join(out).replace(sheet,uid("power-review-sheet")).replace('(project "main_pcie_slice"','(project "main_power_pin_review"')+"\n"

def package_files(pins, out):
    if set(pins)!=set(GRID):
        raise ValueError("Vendor ball identities do not match the FBG676 physical matrix.")
    out=Path(out)
    net_by_ball={r[2]:endpoints(r)[0] for r in LANES}
    ddr_count=generate_ddr(pins,out)
    generate_power(out)
    net_by_ball.update({b:n for n,b,c in DDR})
    groups=Counter()
    with (out/"main_package_connections.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["ball","vendor_name","bank","x_mm","y_mm","assigned_signal_net","power_group","assignment_status"])
        for ball,(x,y) in GRID.items():
            p=pins[ball]
            power=power_group(p["name"])
            if power: groups[power]+=1
            writer.writerow([ball,p["name"],p["bank"],x,y,net_by_ball.get(ball,""),power,
                             ("reference_ddr3" if net_by_ball[ball].startswith("DDR3_") else "reference_pcie") if ball in net_by_ball else "supply_review" if power else "unassigned"])
    (out/"main_power_pin_review.kicad_sch").write_text(power_schematic(pins),encoding="utf-8")
    base=placement()
    insertion=[]
    for i,n in enumerate(sorted(n for n,_,_ in DDR),29):
        insertion.append(f'(net {i} "{n}")')
    base=base.replace('(net 28 "PCIE_TX3_P_FPGA")','(net 28 "PCIE_TX3_P_FPGA")\n'+"\n".join(insertion))
    netids={name:int(n) for n,name in re.findall(r'\(net (\d+) "([^"]+)"\)',base)}
    # Retain audited PCIe and DDR3 signal subsets; leave other pads unconnected.
    fp=['(footprint "OptyCore:FBG676_REVIEW" (layer "F.Cu") (at 75 45) (attr smd)',
        '(property "Reference" "U1" (at 0 -15 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))',
        '(property "Value" "XC7A200T_FBG676_REVIEW" (at 0 15 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))',
        '(fp_rect (start -13.5 -13.5) (end 13.5 13.5) (stroke (width 0.15) (type default)) (fill none) (layer "F.Fab"))',
        '(fp_circle (center -12.8 -13) (end -12.5 -13) (stroke (width 0.15) (type default)) (fill none) (layer "F.Fab"))']
    for ball,(x,y) in GRID.items():
        name=net_by_ball.get(ball)
        net=f' (net {netids[name]} "{name}")' if name else ""
        fp.append(f'(pad "{ball}" smd circle (at {x} {y}) (size 0.5 0.5) (layers "F.Cu" "F.Mask"){net} (uuid "{uid("bga-"+ball)}"))')
    fp.append(')')
    # No Edge.Cuts or paste, no routed copper. Exports are for engineering review.
    base=base.replace('(gr_text "FPGA BGA TBD"','(gr_text "BGA REVIEW ONLY"').replace('(at 75 45) (layer "F.Fab")','(at 75 20) (layer "F.Fab")')
    pcb=base.rstrip()[:-1]+"\n"+"\n".join(fp)+"\n)\n"
    (out/"main_a0_bga_review.kicad_pcb").write_text(pcb,encoding="utf-8")
    routing={"status":"unrouted engineering requirements","ddr3_groups":{g:[n for n,_,_ in DDR if route_group(n)==g] for g in sorted({route_group(n) for n,_,_ in DDR})},"pcie_groups":sorted({r[0] for r in LANES}),"stackup":None,"controlled_impedance_geometry":None,"via_geometry":None,"manufacturer_rules":None,"source":"AMD UG586 general memory routing guidelines"}
    (out/"main_routing_requirements.json").write_text(json.dumps(routing,indent=2)+"\n",encoding="utf-8")
    report={"package_balls":len(GRID),"pcie_assigned":len(LANES),"ddr3_assigned":ddr_count,"power_groups":dict(sorted(groups.items())),
            "remaining_unassigned":len(GRID)-len(net_by_ball),"pitch_mm":1,"body_mm":27,
            "provisional_pad_diameter_mm":0.5,"fabrication_ready":False}
    (out/"main_package_report.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    return report




