"""Validated CPU reference runtime for OptyCore fixed-model manifests."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

FORMAT = "optycore-network-i8-v1"
SHIFT = 24
MAX_LAYERS = 8
MAX_DIM = 256
MAX_BYTES = 8 * 1024 * 1024


def _integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def validate(plan):
    if not isinstance(plan, dict) or plan.get("format") != FORMAT:
        raise ValueError("unsupported fixed-model format")
    layers = plan.get("layers")
    if not isinstance(layers, list) or not 1 <= len(layers) <= MAX_LAYERS:
        raise ValueError("invalid layer count")
    previous = None
    for i, layer in enumerate(layers):
        if not isinstance(layer, dict):
            raise ValueError("invalid layer object")
        n, m = layer.get("inputs"), layer.get("outputs")
        if not _integer(n, 1, MAX_DIM) or not _integer(m, 1, MAX_DIM):
            raise ValueError("invalid layer dimensions")
        if previous is not None and n != previous:
            raise ValueError("layer dimensions do not connect")
        previous = m
        weights, bias = layer.get("weights"), layer.get("bias")
        if not isinstance(weights, list) or len(weights) != m or not isinstance(bias, list) or len(bias) != m:
            raise ValueError("invalid tensor shape")
        for row, b in zip(weights, bias):
            if not isinstance(row, list) or len(row) != n or not all(_integer(w, -127, 127) for w in row):
                raise ValueError("invalid int8 weights")
            if not _integer(b, -2**31+1, 2**31-1) or abs(b) + 128*sum(abs(w) for w in row) > 2**31-1:
                raise ValueError("int32 accumulator may overflow")
        scale = layer.get("output_scale")
        if type(scale) not in (int, float) or not math.isfinite(scale) or scale <= 0:
            raise ValueError("invalid output scale")
        if i < len(layers)-1:
            if layer.get("activation") not in ("identity", "relu") or not _integer(layer.get("multiplier"), 1, 2**31-1):
                raise ValueError("invalid intermediate operation")
        elif layer.get("activation") != "identity" or layer.get("multiplier") is not None:
            raise ValueError("final layer must return raw accumulators")
    if plan.get("inputs") != layers[0]["inputs"] or plan.get("outputs") != layers[-1]["outputs"]:
        raise ValueError("invalid network shape")
    return plan


def requantize(acc, multiplier, activation):
    """Signed round-nearest, ties away from zero, then clamp to signed int8."""
    product = acc * multiplier
    magnitude = (abs(product) + (1 << (SHIFT-1))) >> SHIFT
    rounded = -magnitude if product < 0 else magnitude
    return max(0 if activation == "relu" else -128, min(127, rounded))


def run(plan, inputs):
    validate(plan)
    if not isinstance(inputs, (list, tuple)) or len(inputs) != plan["inputs"] or not all(_integer(x, -128, 127) for x in inputs):
        raise ValueError("expected signed int8 input vector")
    values = list(inputs)
    for i, layer in enumerate(plan["layers"]):
        values = [b + sum(x*w for x, w in zip(values, row))
                  for row, b in zip(layer["weights"], layer["bias"])]
        if i < len(plan["layers"])-1:
            values = [requantize(v, layer["multiplier"], layer["activation"]) for v in values]
    return {"backend": "cpu-reference", "hardware_accelerated": False,
            "accumulators": values, "output_scale": plan["layers"][-1]["output_scale"]}


def load_manifest(path):
    with Path(path).open("rb") as f:
        raw = f.read(MAX_BYTES+1)
    if len(raw) > MAX_BYTES:
        raise ValueError("manifest too large")
    return validate(json.loads(raw))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("inputs", nargs="+", type=int)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(run(load_manifest(args.manifest), args.inputs)))
    except (OSError, ValueError, OverflowError) as exc:
        parser.exit(2, f"optycore accelerator: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
