"""Verify review schematics against their data using KiCad-exported XML netlists."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from .main_ddr3 import DDR
from .main_power import VTT_PINS,PASSIVES

def net_nodes(path):
    root=ET.parse(path).getroot()
    return {n.attrib["name"].lstrip("/"): {(x.attrib["ref"],x.attrib["pin"]) for x in n.findall("node")}
            for n in root.findall("./nets/net")}

def check(ddr_xml,vtt_xml):
    ddr=net_nodes(ddr_xml)
    for i,(net,ball,contact) in enumerate(DDR):
        expected={(f"U{201+i//18}",ball),(f"J{201+i//18}",str(contact))}
        if ddr.get(net)!=expected: raise ValueError(f"{net}: expected {expected}, found {ddr.get(net)}")
    power=net_nodes(vtt_xml)
    expected={}
    for pin,_,net in VTT_PINS:expected.setdefault(net,set()).add(("U301",pin))
    for ref,_,a,b in PASSIVES:
        expected.setdefault(a,set()).add((ref,"1"))
        expected.setdefault(b,set()).add((ref,"2"))
    for net,nodes in expected.items():
        if power.get(net)!=nodes: raise ValueError(f"{net}: unexpected VTT netlist nodes {power.get(net)}")
    print(f"Verified {len(DDR)} DDR3 and {len(expected)} DDR VTT review nets against exported XML.")

if __name__=="__main__":check(*(Path(x) for x in sys.argv[1:]))
