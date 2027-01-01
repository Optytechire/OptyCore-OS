import unittest
from hardware.main_pcie import LANES
from hardware.audit_fpga_pinout import parse_csv, expected_name, audit, symbol

class PinoutAudit(unittest.TestCase):
    def test_parser(self):
        pins=parse_csv(b"Vendor header\nPin,Pin Name,Bank\nD10,MGTPTXP3_216,216\nC10,MGTPTXN3_216,216\n")
        self.assertEqual(pins["D10"],{"name":"MGTPTXP3_216","bank":"216"})
        with self.assertRaises(ValueError):
            parse_csv(b"Pin,Pin Name\nD10,A\nD10,B\n")
    def test_mapping_and_symbol(self):
        pins={r[2]:{"name":expected_name(r),"bank":"216"} for r in LANES}
        # Synthetic rows exercise cardinality validation only; not actual pin assignments.
        for i in range(676-len(pins)):
            pins[f"TEST{i}"]={"name":"SYNTHETIC","bank":""}
        self.assertEqual(audit(pins)["verified_pcie_signal_balls"],18)
        self.assertEqual(symbol(pins).count("(pin passive line"),676)
        pins["D10"]["name"]="WRONG"
        with self.assertRaises(ValueError): audit(pins)
