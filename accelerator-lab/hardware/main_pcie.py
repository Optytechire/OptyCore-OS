"""Generate a preliminary main-card PCIe signal schematic and placement study.

Pin assignments are the AC701 reference mapping, UG952 v1.4 Table 1-12.
Only the documented transceiver subset is included (NOT full BGA or edge pinout).
"""
import csv
import uuid
from pathlib import Path

ROOT=Path(__file__).parent/"pcb"
SOURCE="https://docs.amd.com/api/khub/documents/9uY8E5K7FZWRB1nL_I4sRg/content"
# FPGA direction; connector pin names from the reference board, not the host.
LANES=[
 ("TX0","P","D10","A16"),("TX0","N","C10","A17"),
 ("RX0","P","D12","B14"),("RX0","N","C12","B15"),
 ("TX1","P","B9","A21"),("TX1","N","A9","A22"),
 ("RX1","P","B13","B19"),("RX1","N","A13","B20"),
 ("TX2","P","D8","A25"),("TX2","N","C8","A26"),
 ("RX2","P","D14","B23"),("RX2","N","C14","B24"),
 ("TX3","P","B7","A29"),("TX3","N","A7","A30"),
 ("RX3","P","B11","B27"),("RX3","N","A11","B28"),
 ("REFCLK","P","F11","A13"),("REFCLK","N","E11","A14"),
]

def uid(name): return str(uuid.uuid5(uuid.NAMESPACE_URL,"optycore-main-a0/"+name))
def effect(): return '(effects (font (size 1.27 1.27)))'
def signal(row): return "PCIE_"+row[0]+"_"+row[1]
def coupled(row): return row[0].startswith("TX") or row[0]=="REFCLK"
def endpoints(row):
    s=signal(row)
    return (s+"_FPGA",s+"_EDGE") if coupled(row) else (s,s)
def capacitors():
    return [(f"C{i+1}",row,*endpoints(row)) for i,row in enumerate(r for r in LANES if coupled(r))]

def block_symbol(name, reference, pins):
    out=[f'(symbol "OptyCore:{name}" (pin_names (offset 0.5)) (in_bom yes) (on_board yes)',
         f'(property "Reference" "{reference}" (at 0 2.54 0) {effect()})',
         f'(property "Value" "{name}" (at 0 -{2.54*len(pins):.2f} 0) {effect()})',
         f'(symbol "{name}_0_1" (rectangle (start -2.54 1.27) (end 24.13 {-2.54*(len(pins)-1)-1.27:.2f}) (stroke (width 0.254) (type default)) (fill (type background))))',
         f'(symbol "{name}_1_1"']
    for i,(number,net) in enumerate(pins):
        out.append(f'(pin passive line (at -5.08 {-2.54*i:.2f} 0) (length 2.54) (name "{net}" {effect()}) (number "{number}" {effect()}))')
    out.append('))')
    return out

def instance(name,ref,x,y,pins):
    out=[f'(symbol (lib_id "OptyCore:{name}") (at {x} {y} 0) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid "{uid(ref)}")',
         f'(property "Reference" "{ref}" (at {x+10.16:.2f} {y-5.08:.2f} 0) {effect()})',
         f'(property "Value" "{name}" (at {x+10.16:.2f} {y-2.54:.2f} 0) {effect()})']
    for pin,_ in pins: out.append(f'(pin "{pin}" (uuid "{uid(ref+pin)}"))')
    out.append(f'(instances (project "main_pcie_slice" (path "/{uid("sheet")}" (reference "{ref}") (unit 1)))))')
    return out

def wire_label(ref,i,x,y,net):
    left=x-25.4; right=x-5.08
    return [f'(wire (pts (xy {left:.2f} {y:.2f}) (xy {right:.2f} {y:.2f})) (stroke (width 0) (type default)) (uuid "{uid(f"wire{ref}-{i}")}"))',
            f'(label "{net}" (at {left:.2f} {y:.2f} 0) (effects (font (size 1.0 1.0)) (justify left bottom)) (uuid "{uid(f"label{ref}-{i}")}"))']

def schematic():
    fp=[(r[2],signal(r)) for r in LANES]
    edge=[(r[3],signal(r)) for r in LANES]
    out=[f'(kicad_sch (version 20231120) (generator "eeschema") (uuid "{uid("sheet")}") (paper "A3") (lib_symbols']
    out+=block_symbol("XC7A200T_FBG676_GTP_SUBSET","U",fp)
    out+=block_symbol("PCIE_X4_EDGE_SIGNAL_SUBSET","J",edge)
    out+=block_symbol("AC_COUPLING","C",[("1","FPGA"),("2","EDGE")])
    out.append(')')
    for ref,name,x,y,pins,side in [("U1","XC7A200T_FBG676_GTP_SUBSET",88.9,38.1,fp,0),("J1","PCIE_X4_EDGE_SIGNAL_SUBSET",190.5,38.1,edge,1)]:
        out+=instance(name,ref,x,y,pins)
        for i,row in enumerate(LANES): out+=wire_label(ref,i,x,y+2.54*i,endpoints(row)[side])
    for i,(ref,row,left,right) in enumerate(capacitors()):
        x=76.2+(i%3)*101.6; y=119.38+(i//3)*25.4
        out+=instance("AC_COUPLING",ref,x,y,[("1","FPGA"),("2","EDGE")])
        out+=wire_label(ref,0,x,y,left)
        out+=wire_label(ref,1,x,y+2.54,right)
        value="10 nF reference clock (review)" if row[0]=="REFCLK" else "TX capacitance TBD"
        out.append(f'(text "{value}" (at {x+12.7:.2f} {y+10.16:.2f} 0) {effect()} (uuid "{uid("note"+ref)}"))')
    out.append(f'(text "MAIN A0 - PCIe lane slice ONLY. Power, reset, presence, full pinout, footprints and SI not validated." (at 15.24 15.24 0) {effect()} (uuid "{uid("warning")}"))')
    out.append(')')
    return "\n".join(out)+"\n"

def placement():
    """Deliberately no edge cuts or BGA/connector footprints: not a fabrication file."""
    p=['(kicad_pcb (version 20240108) (generator "pcbnew") (general (thickness 1.6)) (paper "A4")',
       '(layers (0 "F.Cu" signal) (31 "B.Cu" signal) (37 "F.SilkS" user "f.silkscreen") (38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user) (49 "F.Fab" user))',
       '(setup (pad_to_mask_clearance 0))','(net 0 "")']
    nets=sorted({n for r in LANES for n in endpoints(r)})
    ids={n:i+1 for i,n in enumerate(nets)}
    for n,i in ids.items(): p.append(f'(net {i} "{n}")')
    p.extend(['(gr_rect (start 0 0) (end 150 100) (stroke (width 0.15) (type default)) (fill none) (layer "F.Fab"))',
              '(gr_text "MAIN A0 CONCEPT - NO EDGE CONTACTS / NO FABRICATION" (at 75 5) (layer "F.Fab") (effects (font (size 2 2) (thickness 0.2))))',
              '(gr_rect (start 55 25) (end 95 65) (stroke (width 0.15) (type default)) (fill none) (layer "F.Fab"))',
              '(gr_text "FPGA BGA TBD" (at 75 45) (layer "F.Fab") (effects (font (size 2 2) (thickness 0.2))))',
              '(gr_rect (start 40 77) (end 110 95) (stroke (width 0.15) (type default)) (fill none) (layer "F.Fab"))',
              '(gr_text "PCIe CONNECTOR KEEP-OUT TBD" (at 75 88) (layer "F.Fab") (effects (font (size 1.5 1.5) (thickness 0.2))))'])
    for i,(ref,row,left,right) in enumerate(capacitors()):
        x=60+3*i;y=70
        p.append(f'(footprint "Capacitor_SMD:C_0402_1005Metric" (layer "F.Cu") (at {x} {y}) (uuid "{uid("fp"+ref)}") (path "/{uid("sheet")}/{uid(ref)}") (attr smd)')
        p.append(f'(property "Reference" "{ref}" (at 0 -1.2 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))')
        p.append('(property "Value" "AC_TBD" (at 0 1.2 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))')
        for j,(offset,net) in enumerate([(-0.5,left),(0.5,right)],1):
            p.append(f'(pad "{j}" smd roundrect (at {offset} 0) (size 0.55 0.62) (layers "F.Cu" "F.Mask") (roundrect_rratio 0.2) (net {ids[net]} "{net}") (uuid "{uid(ref+str(j))}"))')
        p.append(')')
    p.append(')')
    return "\n".join(p)+"\n"

def main():
    ROOT.mkdir(exist_ok=True)
    (ROOT/"main_pcie_slice.kicad_sch").write_text(schematic(),encoding="utf-8")
    (ROOT/"main_a0_placement.kicad_pcb").write_text(placement(),encoding="utf-8")
    with (ROOT/"pcie_reference_pinmap.csv").open("w",newline="",encoding="utf-8") as file:
        writer=csv.writer(file,lineterminator="\n")
        writer.writerow(["signal","fpga_ball","edge_contact","ac_coupled","source"])
        for row in LANES: writer.writerow([signal(row),row[2],row[3],coupled(row),"UG952 v1.4 table 1-12"])

if __name__=="__main__": main()
