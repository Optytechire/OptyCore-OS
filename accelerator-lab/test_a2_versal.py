import tempfile
import unittest
from pathlib import Path
from hardware.a2_versal import TARGET,generate,validate
from optycore.unified_memory import allocate_pool,GIB

class A2Tests(unittest.TestCase):
    def test_reference(self):
        self.assertTrue(validate())
        self.assertEqual(TARGET["memory"]["pool_capacity_gib"],20)
        self.assertEqual(TARGET["memory"]["width_bits"],160)
        with tempfile.TemporaryDirectory() as d:
            generate(d)
            pcb=(Path(d)/"a2_floorplan.kicad_pcb").read_text()
            self.assertEqual(pcb.count("LPDDR5X CH"),5)
            self.assertNotIn('(layer "Edge.Cuts")',pcb)
            self.assertTrue((Path(d)/"active_target.json").exists())
    def test_pool(self):
        r=allocate_pool(capacity_bytes=20*GIB,system_reserved_bytes=2*GIB,
                        weight_bytes=12*GIB,kv_bytes=2*GIB,workspace_bytes=2*GIB)
        self.assertEqual(r["remaining_bytes"],2*GIB)
        self.assertFalse(r["hardware_verified"])
        with self.assertRaises(ValueError):
            allocate_pool(capacity_bytes=20*GIB,system_reserved_bytes=2*GIB,
                          weight_bytes=20*GIB,kv_bytes=0,workspace_bytes=0)
