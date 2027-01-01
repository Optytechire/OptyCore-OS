import tempfile
import unittest
from pathlib import Path
from optycore.platform_memory import plan_profile,GIB
from hardware.platform_candidates import generate,CANDIDATES

class PlatformTests(unittest.TestCase):
    def plan(self,platform,weights,**kw):
        return plan_profile(platform,system_reserved_bytes=8*GIB,weight_bytes=weights*GIB,
                            kv_bytes=8*GIB,workspace_bytes=4*GIB,**kw)
    def test_192_vs_128(self):
        self.assertEqual(self.plan("ryzen-ai-max-pro-495",130)["remaining_bytes"],42*GIB)
        with self.assertRaises(ValueError):self.plan("nvidia-thor-t5000",130)
        self.assertEqual(self.plan("nvidia-gb10",100)["remaining_bytes"],8*GIB)
    def test_gpu_cap_and_observed(self):
        with self.assertRaises(ValueError):self.plan("ryzen-ai-max-pro-495",150)
        with self.assertRaises(ValueError):self.plan("ryzen-ai-max-pro-495",100,observed_gpu_available_bytes=90*GIB)
        with self.assertRaises(ValueError):self.plan("ryzen-ai-max-pro-495",100,observed_capacity_bytes=196*GIB)
        self.assertFalse(self.plan("ryzen-ai-max-pro-495",100)["runtime_verified"])
    def test_floorplan(self):
        with tempfile.TemporaryDirectory() as d:
            generate(d)
            pcb=(Path(d)/"thor_carrier_floorplan.kicad_pcb").read_text()
            self.assertIn("(start 35 25) (end 135 112)",pcb)
            self.assertNotIn('(layer "Edge.Cuts")',pcb)
            self.assertTrue(CANDIDATES["active_revision_unchanged"])
