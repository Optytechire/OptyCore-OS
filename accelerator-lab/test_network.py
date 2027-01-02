import copy
import json
import unittest
from pathlib import Path
from network import compile_network, emit_network, vectors
from optycore.accelerator import requantize, run, validate, SHIFT


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.plan = compile_network(json.loads(
            (Path(__file__).parent/"examples/network.json").read_text()))

    def test_float_reference(self):
        result = run(self.plan, [4, -4])
        values = [v*result["output_scale"] for v in result["accumulators"]]
        for actual, expected in zip(values, [0.5, -0.375]):
            self.assertAlmostEqual(actual, expected, delta=0.005)
        self.assertFalse(result["hardware_accelerated"])

    def test_rounding_clipping_relu(self):
        half = 1 << (SHIFT-1)
        self.assertEqual(requantize(1, half, "identity"), 1)
        self.assertEqual(requantize(-1, half, "identity"), -1)
        self.assertEqual(requantize(-500, half, "identity"), -128)
        self.assertEqual(requantize(500, half, "identity"), 127)
        self.assertEqual(requantize(-1, half, "relu"), 0)

    def test_invalid_manifest(self):
        for change in ("shape", "weight", "activation", "overflow"):
            p = copy.deepcopy(self.plan)
            if change == "shape":
                p["layers"][1]["inputs"] = 3
            elif change == "weight":
                p["layers"][0]["weights"][0][0] = 128
            elif change == "activation":
                p["layers"][0]["activation"] = "softmax"
            else:
                p["layers"][0]["bias"][0] = 2**31-1
            with self.assertRaises(ValueError):
                validate(p)

    def test_exhaustive_vectors(self):
        all_vectors = list(vectors(self.plan))
        self.assertEqual(len(all_vectors), 65536)
        self.assertEqual(len({v.split()[0] for v in all_vectors}), 65536)

    def test_rtl_determinism(self):
        result = emit_network(self.plan)
        self.assertIn("module fixed_network", result)
        self.assertIn("fixed_layer_1", result)
        self.assertEqual(result, emit_network(self.plan))


if __name__ == "__main__":
    unittest.main()
