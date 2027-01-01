"""AC701 UG952 Table 1-4 DDR3 reference signal mapping; not a qualified memory layout."""
import csv
from pathlib import Path
from .main_pcie import LANES, uid, block_symbol, instance, wire_label, effect

def rows(prefix, balls, contacts):
    return [(f"DDR3_{prefix}{i}",b,int(c)) for i,(b,c) in enumerate(zip(balls.split(),contacts.split(),strict=True))]

DDR=rows("A","M4 J3 J1 L4 K5 M7 K1 M6 H1 K3 N7 L5 L7 N6 L3 K2","98 97 96 95 92 91 90 86 89 85 107 84 83 119 80 78")
DDR+=rows("BA","N1 M1 H2","109 108 79")
DDR+=rows("D","AB6 AA8 Y8 AB5 AA5 Y5 Y6 Y7 AF4 AF5 AF3 AE3 AD3 AC3 AB4 AA4 AC2 AB2 AF2 AE2 Y1 Y2 AC1 AB1 Y3 W3 W6 V6 W4 W5 W1 V1 G2 D1 E1 E2 F2 A2 A3 C2 C3 D3 A4 B4 C4 D4 D5 E5 F4 G4 K6 K7 K8 L8 J5 J6 G6 H6 F7 F8 G8 H8 D6 E6",
"5 7 15 17 4 6 16 18 21 23 33 35 22 24 34 36 39 41 51 53 40 42 50 52 57 59 67 69 56 58 68 70 129 131 141 143 130 132 140 142 147 149 157 159 146 148 158 160 163 165 175 177 164 166 174 176 181 183 191 193 180 182 192 194")
DDR+=rows("DM","AC6 AC4 AA3 U7 G1 F3 G5 H9","11 28 46 63 136 153 170 187")
for i,(n,p,cn,cp) in enumerate([("W8","V8",10,12),("AE5","AD5",27,29),("AE1","AD1",45,47),("V2","V3",62,64),("B1","C1",135,137),("A5","B5",152,154),("H4","J4",169,171),("G7","H7",186,188)]):
    DDR.extend([(f"DDR3_DQS{i}_N",n,cn),(f"DDR3_DQS{i}_P",p,cp)])
DDR += [("DDR3_"+n,b,c) for n,b,c in [
    ("ODT0","R2",116),("ODT1","U2",120),("RESET_B","N8",30),("S0_B","T3",114),
    ("S1_B","T2",121),("TEMP_EVENT","U1",198),("WE_B","R1",113),("CAS_B","T4",115),
    ("RAS_B","P1",110),("CKE0","P4",73),("CKE1","N4",74),("CLK0_N","L2",103),
    ("CLK0_P","M2",101),("CLK1_N","N2",104),("CLK1_P","N3",102)]]

def route_group(net):
    s=net.removeprefix("DDR3_")
    if s.startswith("DQS"):return "BYTE"+s[3]
    if s.startswith("DM"):return "BYTE"+s[2]
    if s.startswith("D") and s[1:].isdigit():return "BYTE"+str(int(s[1:])//8)
    if s.startswith("CLK"):return "CLOCK"
    return "COMMAND_CONTROL"

def validate(pins):
    nets,balls,contacts=zip(*DDR)
    if len(DDR)!=122 or any(len(set(x))!=len(DDR) for x in (nets,balls,contacts)):
        raise ValueError("Unexpected DDR3 mapping cardinality or duplicate pin")
    if set(balls)&{r[2] for r in LANES}:raise ValueError("DDR3 conflicts with PCIe")
    for n,b,c in DDR:
        p=pins.get(b,{})
        if not p.get("name","").startswith("IO_") or p.get("bank") not in ("33","34","35"):
            raise ValueError(f"{n}: {b} is not a vendor DDR-compatible IO bank 33-35: {p}")
    return len(DDR)

def generate(pins,out):
    validate(pins)
    out=Path(out)
    with (out/"main_ddr3_pinmap.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.writer(f);w.writerow(["net","FPGA_ball","SODIMM_contact","bank","routing_group","source"])
        for n,b,c in DDR:w.writerow([n,b,c,pins[b]["bank"],route_group(n),"AMD UG952 Table 1-4"])
    chunks=[DDR[i:i+18] for i in range(0,len(DDR),18)]
    sheet=uid("ddr3-sheet")
    lines=[f'(kicad_sch (version 20231120) (generator "eeschema") (uuid "{sheet}") (paper "A0") (lib_symbols']
    for i,chunk in enumerate(chunks):
        lines+=block_symbol(f"DDR_FPGA_{i}","U",[(b,n) for n,b,c in chunk])
        lines+=block_symbol(f"DDR_SOCKET_{i}","J",[(str(c),n) for n,b,c in chunk])
    lines.append(")")
    for i,chunk in enumerate(chunks):
        x=90+(i%3)*330;y=45+(i//3)*85
        for j,(sx,name,ref,lp) in enumerate([(x,f"DDR_FPGA_{i}",f"U{201+i}",[(b,n) for n,b,c in chunk]),(x+155,f"DDR_SOCKET_{i}",f"J{201+i}",[(str(c),n) for n,b,c in chunk])]):
            lines+=instance(name,ref,sx,y,lp)
            for k,(_,n) in enumerate(lp):lines+=wire_label(ref,k,sx,y+2.54*k,n)
    lines.append(f'(text "DDR3 reference signal mapping only - U201+ and J201+ are fragments, supply and termination not complete" (at 20 15 0) {effect()} (uuid "{uid("ddr-warning")}"))')
    lines.append(")")
    data="\n".join(lines).replace(uid("sheet"),sheet).replace('(project "main_pcie_slice"','(project "main_ddr3_review"')+"\n"
    (out/"main_ddr3_review.kicad_sch").write_text(data,encoding="utf-8")
    return len(DDR)
