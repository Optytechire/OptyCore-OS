# optycore.ndjson.v1

The compact Linux runtime accepts one JSON request per line on standard input and writes one JSON response per line on standard output. It does not open a listening socket in protocol mode. Each request has an id, a method, and an optional params object. Each response repeats the id and contains either an ok result or a structured error.

Build the launcher from the repository root, then start it with a writable local database path:

    python3 scripts/build_pyz.py
    python3 dist/optycore-os-0.0.1.pyz --db ./data/optycore.sqlite3 protocol

The first request can discover the current contract, including each method's parameter schema and whether it reads or writes local state:

    {"id":"1","method":"hello"}

Available methods:

| Method | Effect |
| --- | --- |
| hello | Return protocol version, methods, and safety boundaries. |
| agents.list | Read registered agents and active versions. |
| runs.list | Read recent evaluations. |
| runs.get | Read one run, using params.run_id. |
| runs.summary | Read pass rate, latency, model token timing, and runner overhead for params.run_id. |
| runs.compare | Compare params.baseline_id and params.candidate_id on the same recorded workload. |
| versions.propose | Store a candidate using params.agent, params.model, and params.prompt. It does not activate the version. |
| evaluate | Evaluate params.agent and params.version with params.suite, params.backend, and optional params.endpoint and params.repetitions (1–10, up to 200 cases). |
| jobs.submit | Queue an evaluation with the same parameters for a local worker. |
| jobs.list | Read recent evaluation jobs. |
| jobs.get | Read one job, using params.job_id. |

Example evaluation request:

    {"id":"2","method":"evaluate","params":{"agent":"demo-agent","version":2,"backend":"fixture","suite":{"name":"smoke","cases":[{"id":"one","input":"hello","expected":"hello","match":"exact"}]}}}

The fixture backend only demonstrates the workflow. A local Ollama-compatible service is required for a model evaluation. The endpoint must use HTTP on loopback. Redirects and proxies are disabled. The protocol has no promotion method: a human uses the CLI to approve a passing local-model run.

`runs.compare` returns `comparable`, two summaries, measured deltas, and explicit limitations. It does not claim that a faster text response is a better agent. See PERFORMANCE.md for how to interpret the metrics.

`jobs.submit` returns a job ID immediately. A separate local `worker` process claims jobs with a lease, records each evaluation in the same database, and retries abandoned jobs up to the configured attempt limit. Job cancellation is a human CLI operation; it takes effect between test cases. The queue is local to one SQLite database and does not provide remote worker identity or transport yet.

Requests are limited to 1 MB per line. The protocol is local and unauthenticated; give its standard streams only to trusted processes. Reviewer identity is not yet authenticated, so this is a development interface rather than a production security boundary.
