import unittest
from hardware.main_pcie import LANES,signal,coupled,endpoints,capacitors,schematic,placement,ROOT

class MainPCIE(unittest.TestCase):
    def test_reference_mapping(self):
        self.assertEqual(len(LANES),18)
        for i in [2,3]:
            self.assertEqual(len({r[i] for r in LANES}),18)
        self.assertEqual(len(capacitors()),10)
        self.assertEqual({signal(r) for r in LANES if not coupled(r)},
                         {f"PCIE_RX{i}_{p}" for i in range(4) for p in "PN"})

    def test_nets(self):
        s=schematic()
        for row in LANES:
            for n in set(endpoints(row)):
                self.assertEqual(s.count(f'(label "{n}"'),2)
        self.assertNotIn('Edge.Cuts") (uuid',placement())
        self.assertNotIn("(segment ",placement())

    def test_reproducibility(self):
        self.assertEqual((ROOT/"main_pcie_slice.kicad_sch").read_text(),schematic())
        self.assertEqual((ROOT/"main_a0_placement.kicad_pcb").read_text(),placement())
