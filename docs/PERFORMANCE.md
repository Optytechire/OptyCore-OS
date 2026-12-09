# Performance measurement

optycore-os records evidence before claiming that an AI agent has improved. An evaluation run stores the exact inputs, expected text, match rule, output, status, and response time for every case. A candidate comparison uses the same recorded case sequence and CPU architecture. It marks fixture runs, cancelled runs, incomplete case sets, and differing architectures as unsuitable for an inference-performance claim.

## Measurements

| Field | Meaning |
| --- | --- |
| Pass rate | Fraction of the suite's exact or contains checks that passed. This is a narrow correctness signal. |
| Median and 95th percentile latency | Wall-clock response time per completed case, measured by the runner. The 95th percentile uses the nearest-rank rule. |
| Generation tokens/s | Sum of model-reported output tokens divided by sum of model-reported generation durations, over cases with both fields. This excludes prompt evaluation and model loading. |
| Token metric cases | Count of completed cases contributing to the tokens/s figure. |
| Runner CPU time | Process CPU time spent inside completed case calls, summed across those cases. It excludes the separate model server. |
| Runner peak RSS | Highest resident-set size observed for the runner process so far. It is process-wide and can include earlier work; it is not model memory. |
| Host profile | CPU architecture, logical CPU count, and Linux-reported total RAM at run time. |

The local Ollama-compatible adapter reads the documented `prompt_eval_count`, `prompt_eval_cached_count`, `eval_count`, `total_duration`, `load_duration`, `prompt_eval_duration`, and `eval_duration` response fields. Durations are nanoseconds. Missing fields remain absent rather than being estimated. See the [official Ollama API usage documentation](https://github.com/ollama/ollama/blob/main/docs/api/usage.mdx).

## Comparison procedure

1. Keep the suite, model service, hardware allocation, and concurrency settings fixed. Record changes to model, prompt, or runtime separately.
2. Warm the model service if the intended workload is warm inference. Run a separate cold-start test if loading time matters.
3. Use `--repeat` to collect enough cases for latency distributions. The runner caps this at 10 repetitions and 200 total cases. Fewer than 20 completed cases triggers a percentile warning.
4. Run `run-summary` for each run, then `run-compare BASELINE_ID CANDIDATE_ID`. The comparison returns raw differences and percentage changes. Lower latency and higher tokens/s indicate faster execution for this workload; pass rate must also be considered.
5. Review the outputs and limitations before using the separate human promotion command. A comparison never promotes a version.

A synthetic local HTTP server in the test suite verifies metric parsing and comparison arithmetic. It is not a real model benchmark. Exact and contains checks do not establish general model quality, safety, or real-world agent usefulness. Genuine improvement requires representative tasks, richer quality checks, and measurements on the intended machines.
