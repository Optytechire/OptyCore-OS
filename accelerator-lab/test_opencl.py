import importlib.util
import json
import os
import random
import unittest
from pathlib import Path
from network import compile_network
from optycore.accelerator import run
from optycore.accelerator_opencl import OpenCLNetwork, KERNEL


class OpenCLTests(unittest.TestCase):
    def setUp(self):
        self.plan=compile_network(json.loads((Path(__file__).parent/"examples/network.json").read_text()))

    def test_kernel_has_signed_math(self):
        self.assertIn("long product",KERNEL)
        self.assertIn("const char *weights",KERNEL)

    @unittest.skipUnless(importlib.util.find_spec("pyopencl") and os.environ.get("OPTYCORE_TEST_OPENCL"),"optional OpenCL device test")
    def test_device_matches_cpu(self):
        backend=os.environ["OPTYCORE_TEST_OPENCL"]
        session=OpenCLNetwork(self.plan,backend)
        rng=random.Random(42)
        vectors=[[4,-4],[-128,127],[127,-128],[0,0]]+[[rng.randint(-128,127),rng.randint(-128,127)] for _ in range(128)]
        for vec in vectors:
            result=session.infer(vec)
            self.assertEqual(result["accumulators"],run(self.plan,vec)["accumulators"])
            self.assertEqual(result["hardware_accelerated"],backend=="amd-opencl")
        with self.assertRaises(ValueError):
            session.infer([128,0])
        print(f"OpenCL verified on {result['device']}: {len(vectors)} vectors; backend={backend}")
