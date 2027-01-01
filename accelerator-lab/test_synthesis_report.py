import unittest
from hardware.synthesis_report import cell_counts


class ReportTests(unittest.TestCase):
    def test_nested_cells_and_blackbox(self):
        net={"modules":{"top":{"cells":{"a":{"type":"sub"},"b":{"type":"sub"},"c":{"type":"FDRE"}}},
                        "sub":{"cells":{"a":{"type":"LUT6"},"b":{"type":"DSP48E1"}}},
                        "LUT6":{"attributes":{"blackbox":"1"},"cells":{}},
                        "DSP48E1":{"attributes":{"blackbox":"1"},"cells":{}},
                        "FDRE":{"attributes":{"blackbox":"1"},"cells":{}}}}
        self.assertEqual(cell_counts(net,"top"),{"LUT6":2,"DSP48E1":2,"FDRE":1})

    def test_cycle_rejected(self):
        with self.assertRaises(ValueError):
            cell_counts({"modules":{"a":{"cells":{"b":{"type":"a"}}}}},"a")


if __name__ == "__main__":
    unittest.main()
