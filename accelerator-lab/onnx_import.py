"""Import a deliberately restricted pretrained ONNX dense network.

Optional development dependency: onnx. Inference in OptyCore remains standard-library only.
"""
import argparse
import json
import math
from pathlib import Path

from network import compile_network, emit_network
from optycore.accelerator import MAX_DIM, MAX_LAYERS

MAX_FILE_BYTES = 8 * 1024 * 1024


def _shape(value):
    if not value.type.HasField("tensor_type"):
        raise ValueError("expected tensor input/output")
    tensor = value.type.tensor_type
    dimensions = tensor.shape.dim
    if len(dimensions) != 2 or not all(d.HasField("dim_value") for d in dimensions):
        raise ValueError("expected fixed rank-2 tensor [1, width]")
    if dimensions[0].dim_value != 1 or not 1 <= dimensions[1].dim_value <= MAX_DIM:
        raise ValueError("unsupported tensor shape")
    return dimensions[1].dim_value


def import_model(model, scales=None):
    """Lower single-input, single-output sequential Gemm[/Relu] graphs."""
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    graph = model.graph
    if len(graph.input) != 1 or len(graph.output) != 1 or graph.sparse_initializer:
        raise ValueError("expected one input/output and dense initializers")
    if model.functions or model.training_info:
        raise ValueError("local functions and training graphs are unsupported")
    if len(graph.initializer) > 2 * MAX_LAYERS or len(graph.node) > 2 * MAX_LAYERS:
        raise ValueError("graph exceeds research compiler limits")
    tensors = {}
    for tensor in graph.initializer:
        if tensor.name in tensors or tensor.data_location == TensorProto.EXTERNAL or tensor.external_data:
            raise ValueError("duplicate or external initializer")
        if tensor.data_type != TensorProto.FLOAT or not 1 <= len(tensor.dims) <= 2:
            raise ValueError("only float32 rank-1/2 initializers are supported")
        if any(not 1 <= d <= MAX_DIM for d in tensor.dims):
            raise ValueError("initializer dimensions exceed limits")
        tensors[tensor.name] = numpy_helper.to_array(tensor)
    if len(model.opset_import) != 1 or model.opset_import[0].domain not in ("", "ai.onnx"):
        raise ValueError("only the default ONNX opset is supported")
    if not 13 <= model.opset_import[0].version <= 21:
        raise ValueError("supported ONNX opsets: 13 through 21")
    if graph.input[0].type.tensor_type.elem_type != TensorProto.FLOAT or graph.output[0].type.tensor_type.elem_type != TensorProto.FLOAT:
        raise ValueError("expected float32 model input/output")
    if graph.input[0].name in tensors:
        raise ValueError("input cannot also be initializer")
    onnx.checker.check_model(model)
    scale_list = ([1.0] * sum(n.op_type == "Gemm" for n in graph.node)
                  if scales is None else list(scales))
    if not scale_list or len(scale_list) > MAX_LAYERS or any(
        type(s) not in (int, float) or not math.isfinite(s) or s <= 0 for s in scale_list
    ):
        raise ValueError("one positive finite activation scale per Gemm is required")
    width = _shape(graph.input[0])
    current = graph.input[0].name
    layers = []
    seen = {current, *tensors}
    for node in graph.node:
        if node.domain not in ("", "ai.onnx") or len(node.output) != 1 or node.output[0] in seen:
            raise ValueError("unsupported node domain or output")
        if not node.input or node.input[0] != current:
            raise ValueError("only sequential chains without branches are supported")
        attrs = {a.name: helper.get_attribute_value(a) for a in node.attribute}
        if len(attrs) != len(node.attribute):
            raise ValueError("duplicate node attribute")
        if node.op_type == "Gemm":
            if len(layers) >= len(scale_list) or len(node.input) not in (2, 3):
                raise ValueError("Gemm requires weight matrix and optional bias")
            if set(attrs) - {"alpha", "beta", "transA", "transB"} or attrs.get("alpha", 1) != 1 or attrs.get("beta", 1) != 1 or attrs.get("transA", 0) != 0 or attrs.get("transB", 0) not in (0, 1):
                raise ValueError("unsupported Gemm attributes")
            weight = tensors.get(node.input[1])
            if weight is None or weight.ndim != 2:
                raise ValueError("Gemm weights must be constant rank-2 tensors")
            weight = weight if attrs.get("transB", 0) == 1 else weight.T
            nout, nin = weight.shape
            if nin != width:
                raise ValueError("Gemm input dimensions do not connect")
            bias = [0.0] * nout
            if len(node.input) == 3 and node.input[2]:
                b = tensors.get(node.input[2])
                if b is None or b.shape not in ((nout,), (1, nout)):
                    raise ValueError("unsupported Gemm bias")
                bias = b.reshape(-1).tolist()
            layers.append({"weights": weight.tolist(), "bias": bias,
                           "activation_scale": scale_list[len(layers)],
                           "activation": "identity"})
            width = nout
        elif node.op_type == "Relu":
            if len(node.input) != 1 or attrs or not layers or layers[-1]["activation"] != "identity":
                raise ValueError("Relu must immediately follow Gemm")
            layers[-1]["activation"] = "relu"
        else:
            raise ValueError(f"unsupported operator: {node.op_type}")
        current = node.output[0]
        seen.add(current)
    if not layers or len(layers) != len(scale_list) or current != graph.output[0].name or width != _shape(graph.output[0]):
        raise ValueError("inconsistent chain, output shape or scale count")
    # The current hardware returns raw final accumulators.
    if layers[-1]["activation"] != "identity":
        raise ValueError("final Relu is not supported")
    return {"layers": layers}


def load_onnx(path, scales):
    import onnx
    with Path(path).open("rb") as f:
        raw = f.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError("ONNX file exceeds research import limit")
    # Parse bytes, never resolve external tensor paths.
    return import_model(onnx.load_model_from_string(raw), scales)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    scaling = parser.add_mutually_exclusive_group(required=True)
    scaling.add_argument("--scales", nargs="+", type=float)
    scaling.add_argument("--calibration", type=Path, help="JSON list of representative input vectors")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        model = load_onnx(args.model, args.scales)
        report = None
        if args.calibration:
            from calibration import calibrate
            with args.calibration.open("rb") as f:
                raw = f.read(MAX_FILE_BYTES+1)
            if len(raw) > MAX_FILE_BYTES:
                raise ValueError("calibration file exceeds research import limit")
            model, report = calibrate(model, json.loads(raw))
        plan = compile_network(model)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out/"imported.json").write_text(json.dumps(model, indent=2)+"\n", encoding="utf-8")
        (args.out/"network.json").write_text(json.dumps(plan, indent=2)+"\n", encoding="utf-8")
        (args.out/"network.sv").write_text(emit_network(plan), encoding="utf-8")
        if report is not None:
            (args.out/"calibration.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    except (ImportError, OSError, ValueError, OverflowError) as exc:
        parser.exit(2, f"ONNX import: {exc}\n")
    print(f"Compiled {len(plan['layers'])} ONNX Gemm layers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
