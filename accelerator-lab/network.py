"""Compile a small sequential network with fixed weights to SystemVerilog."""
import argparse
import json
from pathlib import Path

from compiler import compile_model, emit_rtl
from optycore.accelerator import FORMAT, SHIFT, MAX_LAYERS, validate, run


def compile_network(model):
    layers = model["layers"]
    if not isinstance(layers, list) or not 1 <= len(layers) <= MAX_LAYERS:
        raise ValueError("unsupported layer count")
    compiled = [compile_model(layer) for layer in layers]
    for i, layer in enumerate(compiled):
        if i == len(compiled)-1:
            if layers[i].get("activation", "identity") != "identity":
                raise ValueError("final activation must be identity")
            layer.update(activation="identity", multiplier=None)
        else:
            activation = layers[i].get("activation", "identity")
            ratio = layer["output_scale"] / compiled[i+1]["activation_scale"]
            multiplier = round(ratio * (1 << SHIFT))
            layer.update(activation=activation, multiplier=multiplier)
    return validate({"format": FORMAT, "inputs": compiled[0]["inputs"],
                     "outputs": compiled[-1]["outputs"], "layers": compiled})


def emit_network(plan):
    validate(plan)
    lines = [emit_rtl(layer, f"fixed_layer_{i}") for i, layer in enumerate(plan["layers"])]
    n, m = plan["inputs"], plan["outputs"]
    lines += ["module fixed_network(",
              f"  input wire [{8*n-1}:0] x,",
              f"  output wire [{32*m-1}:0] y);",
              "  function automatic signed [7:0] rq;",
              "    input signed [31:0] acc;",
              "    input signed [31:0] multiplier;",
              "    input relu;",
              "    reg signed [63:0] p, q;",
              "    begin",
              "      p = acc * multiplier;",
              f"      q = p < 0 ? -(((-p) + 64'sd{1 << (SHIFT-1)}) >>> {SHIFT}) :",
              f"                   ((p + 64'sd{1 << (SHIFT-1)}) >>> {SHIFT});",
              "      if (q > 127) rq = 8'sd127;",
              "      else if (relu && q < 0) rq = 8'sd0;",
              "      else if (q < -128) rq = 8'h80;",
              "      else rq = q[7:0];",
              "    end",
              "  endfunction"]
    source = "x"
    for i, layer in enumerate(plan["layers"]):
        out = "y" if i == len(plan["layers"])-1 else f"acc_{i}"
        if out != "y":
            lines.append(f"  wire [{32*layer['outputs']-1}:0] {out};")
        lines.append(f"  fixed_layer_{i} u_{i}(.x({source}), .y({out}));")
        if out != "y":
            source = f"q_{i}"
            lines.append(f"  wire [{8*layer['outputs']-1}:0] {source};")
            for j in range(layer["outputs"]):
                lines.append(f"  assign {source}[{8*j} +: 8] = rq("
                             f"$signed({out}[{32*j} +: 32]), 32'sd{layer['multiplier']}, "
                             f"1'b{int(layer['activation']=='relu')});")
    lines += ["endmodule", ""]
    return "\n".join(lines)


def vectors(plan):
    """Exhaustive two-dimensional int8 vectors, expected output packed LSB first."""
    if plan["inputs"] != 2:
        raise ValueError("exhaustive fixture requires two inputs")
    for a in range(-128, 128):
        for b in range(-128, 128):
            out = run(plan, [a, b])["accumulators"]
            packed = sum((v & 0xffffffff) << (32*i) for i, v in enumerate(out))
            yield f"{((b & 255)<<8) | (a & 255):04x} {packed:0{8*len(out)}x}\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("model", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--vectors", action="store_true")
    args = p.parse_args()
    plan = compile_network(json.loads(args.model.read_text(encoding="utf-8")))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out/"network.json").write_text(json.dumps(plan, indent=2)+"\n", encoding="utf-8")
    (args.out/"network.sv").write_text(emit_network(plan), encoding="utf-8")
    if args.vectors:
        with (args.out/"vectors.txt").open("w", encoding="ascii") as f:
            f.writelines(vectors(plan))


if __name__ == "__main__":
    main()
