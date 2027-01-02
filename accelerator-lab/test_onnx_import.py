import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from network import compile_network
from onnx_import import import_model, load_onnx, main
from optycore.accelerator import run


@unittest.skipUnless(importlib.util.find_spec("onnx"), "optional ONNX dependency")
class OnnxTests(unittest.TestCase):
    def setUp(self):
        import onnx
        from onnx import helper as h, TensorProto as T
        self.onnx = onnx
        self.scales = [0.125, 0.0625]
        # Identical learned-weight fixture in both ONNX Gemm matrix layouts.
        initializers = [
            h.make_tensor("w0", T.FLOAT, [2, 2], [0.5,-0.5,-0.25,0.25]),
            h.make_tensor("b0", T.FLOAT, [2], [0,0]),
            h.make_tensor("w1", T.FLOAT, [2, 2], [0.75,-0.5,-0.5,0.75]),
            h.make_tensor("b1", T.FLOAT, [1,2], [0.125,-0.125]),
        ]
        nodes = [h.make_node("Gemm", ["x","w0","b0"], ["h"], transB=1),
                 h.make_node("Relu", ["h"], ["r"]),
                 h.make_node("Gemm", ["r","w1","b1"], ["y"])]
        graph = h.make_graph(nodes,"fixture",[h.make_tensor_value_info("x",T.FLOAT,[1,2])],
                             [h.make_tensor_value_info("y",T.FLOAT,[1,2])],initializers)
        self.model = h.make_model(graph, opset_imports=[h.make_opsetid("",13)])

    def test_float_reference(self):
        import numpy as np
        from onnx.reference import ReferenceEvaluator
        plan = compile_network(import_model(self.model,self.scales))
        float_result = ReferenceEvaluator(self.model).run(None, {"x":np.array([[0.5,-0.5]],dtype=np.float32)})[0][0]
        result = run(plan,[4,-4])
        actual = np.asarray(result["accumulators"]) * result["output_scale"]
        np.testing.assert_allclose(actual, float_result, atol=0.005, rtol=0)

    def test_file_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.onnx"
            self.onnx.save(self.model,p)
            self.assertEqual(import_model(self.model,self.scales),load_onnx(p,self.scales))
            self.assertEqual(main([str(p),"--scales","0.125","0.0625","--out",str(Path(d)/"build")]),0)
            self.assertTrue((Path(d)/"build/network.sv").is_file())

    def test_calibration_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.onnx"
            samples=Path(d)/"samples.json"
            self.onnx.save(self.model,p)
            samples.write_text(json.dumps([[0.5,-0.5],[-0.5,0.5],[1,-1]]))
            out=Path(d)/"build"
            self.assertEqual(main([str(p),"--calibration",str(samples),"--out",str(out)]),0)
            report=json.loads((out/"calibration.json").read_text())
            self.assertEqual(report["sample_count"],3)
            self.assertLess(report["max_absolute_error"],0.03)

    def test_external_rejected(self):
        model=copy.deepcopy(self.model)
        model.graph.initializer[0].data_location=self.onnx.TensorProto.EXTERNAL
        with self.assertRaisesRegex(ValueError,"external"):
            import_model(model,self.scales)

    def test_wrong_scales(self):
        with self.assertRaises(ValueError):
            import_model(self.model,[0.125])
        with self.assertRaises(ValueError):
            import_model(self.model,[0.125,float("nan")])

    def test_unsupported_operation(self):
        model=copy.deepcopy(self.model)
        model.graph.node[1].op_type="Sigmoid"
        with self.assertRaisesRegex(ValueError,"unsupported operator"):
            import_model(model,self.scales)

    def test_branched_network_rejected(self):
        model=copy.deepcopy(self.model)
        model.graph.node[2].input[0]="h"
        with self.assertRaisesRegex(ValueError,"sequential"):
            import_model(model,self.scales)


if __name__ == "__main__":
    unittest.main()
