import json
import unittest
from pathlib import Path
from calibration import calibrate


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.model = json.loads((Path(__file__).parent/"examples/network.json").read_text())

    def test_scales_and_measured_error(self):
        data=[[0.5,-0.5],[-0.5,0.5],[0,0],[1,-1]]
        model, report=calibrate(self.model,data)
        self.assertAlmostEqual(model["layers"][0]["activation_scale"],1/127)
        self.assertAlmostEqual(model["layers"][1]["activation_scale"],1/127)
        self.assertEqual(report["sample_count"],4)
        self.assertLess(report["max_absolute_error"],0.03)
        self.assertEqual(self.model["layers"][0]["activation_scale"],0.125)

    def test_invalid_samples(self):
        for samples in ([],[[1]],[[float("nan"),0]],[[True,0]]):
            with self.assertRaises(ValueError):
                calibrate(self.model,samples)

    def test_zero_samples(self):
        model, report=calibrate(self.model,[[0,0]])
        self.assertEqual(model["layers"][0]["activation_scale"],1)
        self.assertEqual(report["sample_count"],1)
