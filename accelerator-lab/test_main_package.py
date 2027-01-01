import tempfile
import unittest
from pathlib import Path
from hardware.main_package import GRID,package_files,power_group
from hardware.main_pcie import LANES
from hardware.main_ddr3 import DDR

class PackageTest(unittest.TestCase):
    def test_grid(self):
        self.assertEqual(len(GRID),676)
        self.assertEqual(GRID["A1"],(-12.5,-12.5))
        self.assertEqual(GRID["AF26"],(12.5,12.5))
        self.assertNotIn("I1",GRID)
    def test_review(self):
        pins={ball:{"name":"GND" if ball=="AF26" else "SYNTHETIC","bank":""} for ball in GRID}
        for _,b,_ in DDR: pins[b]={"name":"IO_SYNTHETIC","bank":"33"}
        with tempfile.TemporaryDirectory() as d:
            result=package_files(pins,d)
            pcb=(Path(d)/"main_a0_bga_review.kicad_pcb").read_text()
            self.assertEqual(pcb.count("smd circle"),676)
            self.assertEqual(result["pcie_assigned"],len(LANES))
            self.assertEqual(result["ddr3_assigned"],122)
            self.assertIn('(net 29 "DDR3_',pcb)
            self.assertTrue((Path(d)/"main_ddr3_review.kicad_sch").is_file())
            self.assertTrue((Path(d)/"main_ddr_vtt_review.kicad_sch").is_file())
            self.assertFalse(result["fabrication_ready"])
            self.assertEqual(result["power_groups"],{"GND":1})
            schematic=(Path(d)/"main_power_pin_review.kicad_sch").read_text()
            self.assertIn('(label "GND"',schematic)
            self.assertNotIn('(layer "Edge.Cuts")',pcb)
            pins.pop("A1")
            with self.assertRaises(ValueError): package_files(pins,d)
    def test_power_groups(self):
        self.assertEqual(power_group("VCCO_14"),"VCCO_14")
        self.assertEqual(power_group("MGTAVTT_216"),"MGTAVTT_216")
        self.assertEqual(power_group("IO_L1P_T0"),"")


