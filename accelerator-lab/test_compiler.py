import json
import unittest
from pathlib import Path
from compiler import compile_model, emit_rtl, quantize, simulate


class CompilerTests(unittest.TestCase):
    def setUp(self):
        self.plan = compile_model(json.loads(
            (Path(__file__).parent / "examples/dense.json").read_text()))

    def test_integer_reference(self):
        self.assertEqual(self.plan["weights"], [[127, -127], [-64, 64]])
        for x in ([4, -4], [-128, 127], [0, 0]):
            self.assertEqual(simulate(self.plan, x),
                             [127*(x[0]-x[1]), -64*(x[0]-x[1])])

    def test_exhaustive_fixture(self):
        for a in range(-128, 128):
            for b in range(-128, 128):
                self.assertEqual(simulate(self.plan, [a, b]),
                                 [127*(a-b), -64*(a-b)])

    def test_float_approximation(self):
        y = simulate(self.plan, [4, -4])
        for value, expected in zip(y, [0.5, -0.25]):
            self.assertAlmostEqual(value*self.plan["output_scale"], expected, delta=0.005)

    def test_clip(self):
        self.assertEqual(quantize([-100, 0, 100], 0.1), [-127, 0, 127])

    def test_input_validation(self):
        for x in ([128, 0], [1], [True, 0]):
            with self.assertRaises(ValueError):
                simulate(self.plan, x)

    def test_overflow(self):
        with self.assertRaises(ValueError):
            compile_model({"weights": [[1]], "bias": [1e30], "activation_scale": 1})

    def test_shape_and_nonfinite(self):
        for weights in ([[1], [1, 2]], [[float("nan")], [1]]):
            with self.assertRaises(ValueError):
                compile_model({"weights": weights, "bias": [0, 0], "activation_scale": 1})

    def test_zero_weights_and_bias(self):
        p = compile_model({"weights": [[0, 0]], "bias": [-2], "activation_scale": 0.5})
        self.assertEqual(simulate(p, [127, -128]), [-4])

    def test_rtl_is_deterministic(self):
        rtl = emit_rtl(self.plan)
        self.assertIn("module optycore_fixed_dense", rtl)
        self.assertIn("-32'sd127", rtl)
        self.assertEqual(rtl, emit_rtl(self.plan))
        with self.assertRaises(ValueError):
            emit_rtl(self.plan, "bad;name")


if __name__ == "__main__":
    unittest.main()
