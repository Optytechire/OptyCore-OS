"""Verify KiCad-exported main PCIe slice connectivity against reference pins."""
import sys
import xml.etree.ElementTree as ET
from main_pcie import LANES,endpoints,capacitors

def expected():
    nets={}
    def add(net,ref,pin): nets.setdefault(net,set()).add((ref,pin))
    for row in LANES:
        left,right=endpoints(row)
        add(left,"U1",row[2]); add(right,"J1",row[3])
    for ref,row,left,right in capacitors():
        add(left,ref,"1"); add(right,ref,"2")
    return nets

def main(path):
    root=ET.parse(path).getroot()
    actual={}
    for net in root.findall(".//nets/net"):
        name=net.attrib["name"].lstrip("/")
        actual[name]={(n.attrib["ref"],n.attrib["pin"]) for n in net.findall("node")}
    want=expected()
    if actual!=want:
        raise SystemExit(f"Main slice connectivity mismatch: expected {want!r}; got {actual!r}")
    print(f"PASS: {len(want)} electrical nets; every mapped FPGA ball, connector contact, coupling pin verified")

if __name__=="__main__": main(sys.argv[1])
