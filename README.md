<p align="center">
  <img src="assets/banner.svg" alt="OptyCore OS — Designed by AI. Built for AI. Governed by Humans." width="100%">
</p>

<h1 align="center">OptyCore OS</h1>
<p align="center"><strong>Designed by AI. Built for AI. Governed by Humans.</strong></p>
<p align="center">A compact Linux foundation for evaluating and operating AI agents with human oversight.</p>

## Release status

**Version 0.0.1 is an early development release.** It runs as a small user-space control layer on Linux. It is not a new kernel, a complete Linux distribution, or a production-ready agent platform. Development and release validation use an isolated Ubuntu 24.04 LTS virtual machine; the same Python launcher has also been exercised on Alpine x86-64 and ARM64 development VMs.

| Area | In 0.0.1 | Planned |
| --- | --- | --- |
| Agent-native interface | Newline-delimited JSON over standard input/output | Versioned remote transport and stronger identity |
| Agent lifecycle | Candidate versions, local evaluation, explicit human promotion | Scoped permissions and authenticated reviewers |
| Execution | Durable local queue, leases, bounded retries, cancellation between cases | Isolated tools and distributed workers |
| Models | Loopback-only Ollama-compatible adapter and fixture backend | Approved remote providers, model placement and automatic quantization |
| Hardware | Host profile and runner resource measurements | Hardware-aware scheduling and model memory budgets |
| Human interface | Read-only local dashboard with run comparisons | Lightweight Desktop and Server editions |

## Architecture

```text
Human reviewer ── promotion decision
       │
       ▼
Agent versions ── evaluation runner ── local model endpoint
       │                  │
       │                  └── results, latency and resource metrics
       └── durable local queue ── unprivileged worker
                          │
                          └── read-only mini visual engine
```

The Linux kernel supplies process isolation, memory management, networking and device support. OptyCore OS 0.0.1 supplies the agent control layer in user space. Agent hosts can propose and evaluate versions through a compact machine-readable protocol; only the separate human CLI can promote one. See [architecture](docs/ARCHITECTURE.md), [protocol](docs/PROTOCOL.md), and [roadmap](docs/ROADMAP.md).

## Try it on Linux

Python 3.12 or newer is required. The runtime has no third-party Python dependencies. From the repository root:

```bash
export PYTHONPATH="$PWD/src"
python3 -m optycore --version
python3 -m optycore --db ./data/optycore.sqlite3 init
python3 -m optycore --db ./data/optycore.sqlite3 agent-create demo-agent \
  --model local-model --prompt-file examples/agent-prompt.txt
python3 -m optycore --db ./data/optycore.sqlite3 evaluate demo-agent \
  --version 1 --suite examples/fixture-suite.json --backend fixture
python3 -m optycore --db ./data/optycore.sqlite3 serve --port 8765
```

Open `http://127.0.0.1:8765/` to view the local dashboard. The fixture backend checks the workflow without running a model and cannot qualify a version for promotion. To use a real local model, point `--backend ollama` at an Ollama-compatible service listening on Linux loopback. The registered model must exist on that service.

```bash
python3 -m optycore --db ./data/optycore.sqlite3 evaluate demo-agent \
  --version 1 --suite path/to/suite.json --backend ollama \
  --endpoint http://127.0.0.1:11435 --repeat 5
python3 -m optycore --db ./data/optycore.sqlite3 run-summary RUN_ID
python3 -m optycore --db ./data/optycore.sqlite3 run-compare BASELINE_ID CANDIDATE_ID
```

The comparison reports pass rate, response-time percentiles and model-reported token throughput. It never activates a version. Promotion requires a passing local-model evaluation and an explicit reviewer command. The reviewer field is not yet authenticated. See [performance measurement](docs/PERFORMANCE.md).

## Build and test

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/build_pyz.py
python3 scripts/package.py
python3 scripts/check_release.py
```

The build produces a single-file `.pyz` launcher and a source ZIP under `dist/`. Both archives use stable file ordering and timestamps and include SHA-256 sidecars. The launcher can run without installing a package: `python3 dist/optycore-os-0.0.1.pyz --help`. The Alpine OpenRC worker packaging is under `packaging/alpine/`; virtual-machine images and credentials are excluded from source archives. See [VM validation](docs/VM_TESTING.md) and [changes](CHANGELOG.md).

## Boundaries

The current evaluator uses exact and contains text checks; these are narrow tests, not proof of general model quality or safety. A faster response does not itself mean a better agent. The local queue shares one SQLite database and does not provide remote distribution. Cancellation cannot interrupt an in-flight model request. The dashboard binds to loopback and is read-only. There is no telemetry, automatic updater, cloud gateway, or remote model connection in this release.

Desktop and Server editions, authenticated approvals, isolated tool execution, remote model policies, hardware-aware scheduling and automatic quantization remain future work. They will be introduced incrementally and measured in virtual machines before release.
