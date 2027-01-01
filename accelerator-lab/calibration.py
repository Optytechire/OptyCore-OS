"""Small-model calibration and quantization-error measurement."""
import copy
import math

from compiler import quantize
from network import compile_network
from optycore.accelerator import run, MAX_DIM, MAX_LAYERS

MAX_SAMPLES = 1024


def _finite_number(value):
    return type(value) in (float, int) and math.isfinite(value)


def _peak(values):
    value = max(abs(v) for v in values)
    if not math.isfinite(value):
        raise ValueError("nonfinite calibration activation")
    return value


def _float_layers(model, samples):
    layers = model.get("layers", [])
    if not isinstance(layers, list) or not 1 <= len(layers) <= MAX_LAYERS:
        raise ValueError("invalid calibration model")
    if not isinstance(samples, list) or not 1 <= len(samples) <= MAX_SAMPLES:
        raise ValueError("calibration requires 1-1024 representative vectors")
    if not layers[0].get("weights") or not layers[0]["weights"][0]:
        raise ValueError("empty calibration layer")
    width = len(layers[0]["weights"][0])
    if not 1 <= width <= MAX_DIM:
        raise ValueError("invalid calibration input width")
    if any(not isinstance(s, list) or len(s) != width or not all(_finite_number(v) for v in s) for s in samples):
        raise ValueError("invalid calibration input vector")
    values = samples
    peaks = []
    for i, layer in enumerate(layers):
        peaks.append(max(_peak(v) for v in values))
        weights, bias = layer["weights"], layer["bias"]
        if not isinstance(weights, list) or not 1 <= len(weights) <= MAX_DIM or len(bias) != len(weights):
            raise ValueError("invalid calibration layer dimensions")
        if any(len(w) != width or not all(_finite_number(v) for v in w) for w in weights) or not all(_finite_number(v) for v in bias):
            raise ValueError("invalid calibration parameters")
        activation = layer.get("activation", "identity")
        if activation not in ("identity", "relu") or (i == len(layers)-1 and activation != "identity"):
            raise ValueError("unsupported activation")
        values = [[sum(x*w for x,w in zip(vector,row)) + b
                   for row,b in zip(weights,bias)] for vector in values]
        for vector in values:
            _peak(vector)
        if activation == "relu":
            values = [[max(0.0,v) for v in vector] for vector in values]
        width = len(weights)
    return peaks, values


def calibrate(model, samples):
    """Derive symmetric scales and evaluate error on the supplied data only."""
    peaks, references = _float_layers(model, samples)
    calibrated = copy.deepcopy(model)
    for layer, peak in zip(calibrated["layers"], peaks):
        # A zero tensor uses unit scale; a small floor avoids subnormal scales.
        layer["activation_scale"] = max(peak/127, 1e-12) if peak else 1.0
    plan = compile_network(calibrated)
    first_scale = calibrated["layers"][0]["activation_scale"]
    errors = []
    for sample, reference in zip(samples, references):
        result = run(plan, quantize(sample, first_scale))
        for q, expected in zip(result["accumulators"], reference):
            errors.append(abs(q * result["output_scale"] - expected))
    report = {"sample_count": len(samples),
              "activation_scales": [layer["activation_scale"] for layer in calibrated["layers"]],
              "mean_absolute_error": sum(errors)/len(errors),
              "max_absolute_error": max(errors),
              "evaluation": "calibration samples only; no held-out accuracy estimate"}
    return calibrated, report
