#!/usr/bin/env python3
"""Measure local llama.cpp generation throughput with a fixed prompt."""

import argparse
import json
import math
import statistics
import urllib.request


PROMPT = (
    "The scheduler groups independent research tasks and leaves completed reports for a reviewer. " * 33
    + "\nSummarize the workflow in plain English."
)
GENERATED_TOKENS = 128


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8080, help="Local llama-server port")
    parser.add_argument("--samples", type=int, default=4, help="Measured requests after one warm-up")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.samples < 2:
        parser.error("Use a valid port and at least two measured requests.")

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    payload = json.dumps({
        "prompt": PROMPT,
        "n_predict": GENERATED_TOKENS,
        "temperature": 0,
        "ignore_eos": True,
        "cache_prompt": False,
    }).encode()
    request = urllib.request.Request(
        f"http://127.0.0.1:{args.port}/completion",
        data=payload,
        headers={"Content-Type": "application/json"},
    )

    measured = []
    for iteration in range(args.samples + 1):
        with opener.open(request, timeout=120) as response:
            timings = json.load(response)["timings"]
        rate = timings["predicted_per_second"]
        if timings["predicted_n"] != GENERATED_TOKENS or not math.isfinite(rate) or rate <= 0:
            raise RuntimeError("The server did not return a valid full-length completion.")
        if iteration:
            measured.append({
                "prompt_tokens": timings["prompt_n"],
                "generated_tokens": timings["predicted_n"],
                "generated_tokens_per_second": rate,
            })

    prompt_counts = {sample["prompt_tokens"] for sample in measured}
    if len(prompt_counts) != 1:
        raise RuntimeError("The evaluated prompt token count changed across measured requests.")
    rates = [sample["generated_tokens_per_second"] for sample in measured]
    print(json.dumps({
        "prompt_tokens": prompt_counts.pop(),
        "generated_tokens": GENERATED_TOKENS,
        "warmup_requests": 1,
        "mean_generated_tokens_per_second": statistics.mean(rates),
        "sample_sd_generated_tokens_per_second": statistics.stdev(rates),
        "samples": measured,
    }, indent=2))


if __name__ == "__main__":
    main()
