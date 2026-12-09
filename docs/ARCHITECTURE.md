# Architecture: 0.0.1

OptyCore OS 0.0.1 builds on an existing Linux kernel and distribution. The release adds a compact user-space layer for agent versions, evaluations, decisions, queueing, and inspection. It does not replace Linux boot, device drivers, package management, or desktop services.

## Components

| Component | Responsibility | Current boundary |
| --- | --- | --- |
| CLI | Agent registration, evaluation, queue control, summaries, and human promotion | Local shell user controls the SQLite file |
| Stdio protocol | Machine-readable agent proposals, evaluations, job submission, and reads | Trusted local process only; no promotion method |
| Evaluator | Execute JSON cases against a fixture or local model adapter | Exact/contains checks; one request at a time per run |
| Local model adapter | POST `/api/generate` to an Ollama-compatible loopback origin | Plain HTTP loopback only; redirects and proxies disabled |
| SQLite store | Versions, runs, case results, decisions, and durable jobs | One local database; no remote transport |
| Worker | Claim leased jobs, renew leases, and record results | Unprivileged OpenRC service on Alpine; local database |
| Mini visual engine | Read-only dashboard and run comparison | Bound to `127.0.0.1`; no remote assets |

## Control and data flow

1. A human creates an agent with a model identifier and system prompt.
2. A trusted local agent host may propose a candidate version through the stdio protocol.
3. An evaluation suite records each input, expected text, match rule, output, status, latency, and available model timing fields.
4. A human inspects the results and may promote a candidate with a separate CLI command. Fixture runs cannot satisfy this gate.
5. Local queued evaluations follow the same path through leased workers. A worker restart can reclaim an expired job, subject to the attempt limit.

## Trust boundaries

The protocol is intentionally limited to standard streams and has no network listener. It assumes its parent process is trusted. The model endpoint must be HTTP on loopback, and the dashboard is read-only on loopback. SQLite file permissions provide the current state boundary. Human reviewer names are recorded but are not authenticated, so they are not yet a production approval mechanism. Tools, remote models, and external actions are outside this release.

## Performance and portability

The launcher is pure Python 3.12+ with no third-party runtime dependencies. It has been exercised on Linux x86-64 and ARM64 virtual machines, but device support requires per-target validation. The performance report distinguishes wall time and model-reported timing from the runner process's own CPU and resident memory. See [PERFORMANCE.md](PERFORMANCE.md). Any future Rust components should be introduced where measurement justifies their cost, while Linux continues to supply the kernel and hardware interfaces.
