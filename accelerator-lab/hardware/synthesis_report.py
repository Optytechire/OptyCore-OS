"""Summarize mapped leaf cells from a Yosys JSON netlist; not a timing report."""
import argparse
from collections import Counter
import json
from pathlib import Path


def cell_counts(netlist, top):
    modules = netlist["modules"]
    def visit(name, active):
        if name in active:
            raise ValueError("recursive netlist hierarchy")
        result = Counter()
        for cell in modules[name].get("cells", {}).values():
            kind = cell["type"]
            detail = modules.get(kind)
            blackbox = detail and detail.get("attributes", {}).get("blackbox", "0")
            if detail and int(blackbox or "0", 2) == 0:
                result.update(visit(kind, active | {name}))
            else:
                result[kind] += 1
        return result
    return visit(top, set())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("netlist", type=Path)
    parser.add_argument("--top", default="fixture_mmio")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    counts = cell_counts(json.loads(args.netlist.read_text()), args.top)
    result = {"top": args.top, "leaf_cells": dict(sorted(counts.items())),
              "lut_cells": sum(v for k,v in counts.items() if k.startswith("LUT")),
              "dsp_cells": sum(v for k,v in counts.items() if k.startswith("DSP")),
              "physical_device": None, "timing_verified": False}
    args.out.write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
