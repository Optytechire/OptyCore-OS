"""Generate the Rev A passive DEBUG adapter, NOT the main PCIe accelerator."""
import json
import uuid
from pathlib import Path

ROOT=Path(__file__).parent/"pcb"
NETS=["GND","VTREF_SENSE","TCK","TMS","TDI","TDO","UART_TX","UART_RX"]
def uid(name): return str(uuid.uuid5(uuid.NAMESPACE_URL,"optycore-debug-a0/"+name))
def effects(): return '(effects (font (size 1.27 1.27)))'

def schematic():
    root=uid("sheet")
    p=['(kicad_sch (version 20231120) (generator "eeschema")',
       f'(uuid "{root}") (paper "A4")',
       '(lib_symbols (symbol "OptyCore:Debug_1x08" (pin_names (offset 0.5)) (in_bom yes) (on_board yes)',
       f'(property "Reference" "J" (at 0 2.54 0) {effects()})',
       f'(property "Value" "Debug_1x08" (at 0 -21.59 0) {effects()})',
       '(symbol "Debug_1x08_0_1" (rectangle (start -2.54 1.27) (end 2.54 -19.05) (stroke (width 0.254) (type default)) (fill (type background))))',
       '(symbol "Debug_1x08_1_1"']
    for i,net in enumerate(NETS):
        p.append(f'(pin passive line (at -5.08 {-2.54*i:.2f} 0) (length 2.54) (name "{net}" {effects()}) (number "{i+1}" {effects()}))')
    p.append(')))')
    for j,x in [(1,76.2),(2,152.4)]:
        y=63.5
        p.append(f'(symbol (lib_id "OptyCore:Debug_1x08") (at {x} {y} 0) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid "{uid("J"+str(j))}")')
        p.append(f'(property "Reference" "J{j}" (at {x} {y-5.08} 0) {effects()})')
        p.append(f'(property "Value" "DEBUG_1x08" (at {x} {y-2.54} 0) {effects()})')
        p.append(f'(property "Footprint" "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical" (at {x} {y+25.4} 0) (effects (font (size 1.27 1.27)) (hide yes)))')
        for i in range(8): p.append(f'(pin "{i+1}" (uuid "{uid(f"J{j}pin{i+1}")}"))')
        p.append(f'(instances (project "debug_adapter" (path "/{root}" (reference "J{j}") (unit 1)))))')
        for i,net in enumerate(NETS):
            py=y+2.54*i; left=x-25.4; right=x-5.08
            p.append(f'(wire (pts (xy {left:.2f} {py:.2f}) (xy {right:.2f} {py:.2f})) (stroke (width 0) (type default)) (uuid "{uid(f"wire{j}-{i}")}"))')
            p.append(f'(label "{net}" (at {left:.2f} {py:.2f} 0) (effects (font (size 1.27 1.27)) (justify left bottom)) (uuid "{uid(f"label{j}-{i}")}"))')
    p.append(f'(text "PASSIVE DEBUG ADAPTER - NO VOLTAGE CONVERSION OR POWER SUPPLY" (at 75 110 0) {effects()} (uuid "{uid("warning")}"))')
    p.append(')')
    return "\n".join(p)+"\n"

def pcb():
    p=['(kicad_pcb (version 20240108) (generator "pcbnew") (general (thickness 1.6)) (paper "A4")',
       '(layers (0 "F.Cu" signal) (31 "B.Cu" signal) (36 "B.SilkS" user "b.silkscreen") (37 "F.SilkS" user "f.silkscreen") (38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user) (46 "B.CrtYd" user "b.courtyard") (47 "F.CrtYd" user "f.courtyard") (48 "B.Fab" user) (49 "F.Fab" user))',
       '(setup (pad_to_mask_clearance 0))','(net 0 "")']
    for i,net in enumerate(NETS,1): p.append(f'(net {i} "{net}")')
    for j,x in [(1,10),(2,35)]:
        p.append(f'(footprint "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical" (layer "F.Cu") (at {x} 8) (uuid "{uid(f"fp{j}")}") (path "/{uid("sheet")}/{uid(f"J{j}")}") (attr through_hole)')
        p.append(f'(property "Reference" "J{j}" (at 0 -2.5 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))')
        p.append('(property "Value" "DEBUG_1x08" (at 0 20.32 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))')
        p.append('(fp_rect (start -1.6 -1.6) (end 1.6 19.38) (stroke (width 0.05) (type default)) (fill none) (layer "F.CrtYd"))')
        for i,net in enumerate(NETS,1):
            shape="rect" if i==1 else "circle"
            p.append(f'(pad "{i}" thru_hole {shape} (at 0 {(i-1)*2.54:.2f}) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask") (net {i} "{net}") (uuid "{uid(f"pad-{j}-{i}")}"))')
        p.append(')')
    for i,net in enumerate(NETS,1):
        y=8+(i-1)*2.54
        p.append(f'(segment (start 10 {y:.2f}) (end 35 {y:.2f}) (width 0.35) (layer "F.Cu") (net {i}) (uuid "{uid(f"trace{i}")}"))')
    p.append(f'(gr_rect (start 0 0) (end 45 34) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts") (uuid "{uid("outline")}"))')
    p.append(f'(gr_text "OPTYCORE DEBUG A0 / PASSIVE" (at 22.5 30) (layer "F.SilkS") (uuid "{uid("silk")}") (effects (font (size 1 1) (thickness 0.15))))')
    p.append(')')
    return "\n".join(p)+"\n"

def main():
    ROOT.mkdir(exist_ok=True)
    (ROOT/"debug_adapter.kicad_sch").write_text(schematic(),encoding="utf-8")
    (ROOT/"debug_adapter.kicad_pcb").write_text(pcb(),encoding="utf-8")
    (ROOT/"debug_pinout.json").write_text(json.dumps({f"J1.{i+1}": {"target":f"J2.{i+1}","net":n} for i,n in enumerate(NETS)},indent=2)+"\n")

if __name__=="__main__": main()
