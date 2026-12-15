# Architecture: 0.0.6 candidate

OptyCore OS 0.0.2 builds on the distribution kernel and services. The compact user-space layer provides agent versions, evaluations, queueing, structured workflows, model metadata, operator decisions and inspection. It does not replace Linux boot or drivers. Ubuntu 24.04 LTS is the package test VM; Debian 13 Stable is the amd64 live/installer image base. The final image has booted live, installed to disk and rebooted in VirtualBox. Updates and recovery remain separate gates.

## Components

| Component | Responsibility | Current boundary |
| --- | --- | --- |
| CLI | Agent registration, evaluation, queue control, summaries, and human promotion | Local shell user controls the SQLite file |
| Stdio protocol | Machine-readable agent proposals, evaluations, job submission, and reads | Trusted local process only; no promotion method |
| Evaluator | Execute JSON cases against a fixture or local model adapter | Exact/contains checks; one request at a time per run |
| Local model adapter | POST `/api/generate` to an Ollama-compatible loopback origin | Plain HTTP loopback only; redirects and proxies disabled |
| SQLite store | Versions, runs, case results, decisions, and durable jobs | One local database; no remote transport |
| Worker | Claim leased jobs, renew leases, and record results | Unprivileged OpenRC service on Alpine; local database |
| Mini visual engine | Read-only dashboard and run comparison | Bound to `127.0.0.1`, accepts loopback Host headers only; no remote assets |
| GGUF registry and planner | Bounded GGUF v3 metadata, Linux CPU/RAM/disk inventory and placement estimate | No tensor validation or GPU execution claim |
| Workflow store and worker | Persist planner, writer, reviewer and reviser messages, events, final draft and approval | One local SQLite host; model calls may replay after a crash |
| Provider adapters | Local llama.cpp chat or HTTPS OpenAI-compatible remote chat | Bounded requests; no arbitrary tools; remote key is only an environment reference |
| Operator API | Token-authenticated task submission, inspection, approval and cancellation | Loopback only; manual control page does not disclose its shared token; no individual accounts |
| Desktop action queue | Per-agent `home.mkdir` proposals and separate human decisions | Only a named home folder may be created; no shell or elevated privileges |
| APT front end | Search, simulate and explicitly install configured Ubuntu/Debian packages | CLI only; installation needs root and runs package maintainer scripts |

## Control and data flow

1. A human creates an agent with a model identifier and system prompt.
2. A trusted local agent host may propose a candidate version through the stdio protocol.
3. An evaluation suite records each input, expected text, match rule, output, status, latency, and available model timing fields.
4. A human inspects the results and may promote a candidate with a separate CLI command. Fixture runs cannot satisfy this gate.
5. Local queued evaluations follow the same path through leased workers. A worker restart can reclaim an expired job, subject to the attempt limit.

## Trust boundaries

The legacy agent protocol is limited to standard streams and has no network listener. The new operator API and local model endpoint bind to loopback; the API requires a bearer token. A remote model origin must use HTTPS. No redirect or proxy is followed by the new adapters. SQLite file permissions remain part of the local state boundary. The operator token identifies one shared role, and reviewer names are self-reported. APT installation is a separate root-only CLI operation and is never available to agents. An application installer UI needs a carefully scoped privileged service before it can ship.

## Desktop action boundary

Version 0.0.4 adds one model-proposable capability, `home.mkdir`. A registered agent has no capabilities unless the local user enables this one during registration. The model can produce a structured proposal, but the workspace stores it as pending and does not create a folder until a separate decision in the local interface. The decision records the OS account running the workspace, rejects reviewer names supplied by the browser and cannot be repeated. The folder operation follows only directories beneath that account's home; on Linux, it opens path components without following symlinks. The session token is embedded in the page and can be retrieved by another local process that can reach the loopback port. It is a cross-site request defense, not individual human authentication or a multi-user security boundary.

## Performance and portability

The launcher is pure Python 3.12+ with no third-party runtime dependencies. It has been exercised on Linux x86-64 and ARM64 virtual machines, but device support requires per-target validation. The performance report distinguishes wall time and model-reported timing from the runner process's own CPU and resident memory. See [PERFORMANCE.md](PERFORMANCE.md). Any future Rust components should be introduced where measurement justifies their cost, while Linux continues to supply the kernel and hardware interfaces.
