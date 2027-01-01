import json
import os
from pathlib import Path
import random
import unittest
from network import compile_network
from optycore.accelerator import run
from optycore.accelerator_hip import run_hip,memory_probe

class HIPTests(unittest.TestCase):
    def setUp(self):
        self.plan=compile_network(json.loads((Path(__file__).parent/"examples/network.json").read_text()))

    def test_missing_code_object(self):
        with self.assertRaisesRegex(ValueError,"trusted"):
            run_hip(self.plan,[0,0],"not-existing.hsaco")

    @unittest.skipUnless(os.environ.get("OPTYCORE_TEST_HIP"),"physical HIP GPU optional")
    def test_memory(self):
        result=memory_probe(int(os.environ.get("OPTYCORE_HIP_DEVICE","0")))
        self.assertEqual(result["memory_roundtrip"],"passed")
        print(result)

    @unittest.skipUnless(os.environ.get("OPTYCORE_HIP_MODULE"),"compiled HIP code object optional")
    def test_kernel_parity(self):
        rng=random.Random(42)
        for v in [[4,-4],[-128,127],[127,-128],[0,0]]+[[rng.randint(-128,127),rng.randint(-128,127)] for _ in range(128)]:
            result=run_hip(self.plan,v,os.environ["OPTYCORE_HIP_MODULE"],int(os.environ.get("OPTYCORE_HIP_DEVICE","0")))
            self.assertEqual(result["accumulators"],run(self.plan,v)["accumulators"])
