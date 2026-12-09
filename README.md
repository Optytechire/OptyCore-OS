<p align="center"><img src="assets/banner.svg" alt="OptyCore OS in blue and green" width="100%"></p>

<h1 align="center">OptyCore OS</h1>
<p align="center"><strong>Designed by AI. Built for AI. Governed by Humans.</strong></p>
<p align="center">A compact Linux foundation for local models, coordinated AI agents, and visible human decisions.</p>

## Release status

**0.0.2 is an early development image and installable user-space package, not a production-ready distribution.** The amd64 live/installer ISO is based on Debian 13 Stable; the OptyCore package and release tests also run in an Ubuntu 24.04 LTS VM. The live image boots to a light Openbox desktop with an offline welcome page. A separate headless Server image and ARM64 image remain future work. No performance gain or general model-quality improvement is claimed without comparable measurements.

| Area | Available now | Next evidence gate |
| --- | --- | --- |
| Agent orchestration | Durable planner → writer → reviewer workflow, event history, cancellation, human artifact approval | Tool isolation, scoped identities and safe retries |
| Models | GGUF v3 metadata registry, conservative CPU memory estimate, local llama.cpp and HTTPS OpenAI-compatible chat adapters | Real-model benchmarks, backend detection and measured placement |
| Human interface | Lightweight live desktop, offline welcome screen, loopback operator API with bearer token and browser panel; read-only evaluation dashboard | Unified Desktop catalogue and remote Server access through a supported secure transport |
| Applications | APT search, installation preview and explicitly confirmed install on Ubuntu/Debian | Graphical catalogue with an isolated privileged installer |
| Agent improvement | Versioned prompts, repeatable evaluations, human promotion and comparison metrics from 0.0.1 | Better evaluation suites and controlled optimisation trials |
| Distribution | Reproducible Python launcher, Debian package, source archive and Debian 13 amd64 live/installer ISO; disk boot tested in a VM | Updates, recovery, ARM64 and headless Server images |

## Architecture

```text
Human operator ── authenticated control panel ── approval or cancellation
                                │
                                ▼
                     SQLite task and event store
                                │
                     unprivileged local worker
                                │
                    planner → writer → reviewer
                                │
                    local llama.cpp / remote API

GGUF registry ── Linux host inventory ── CPU placement estimate
Agent versions ── evaluation queue ── measured comparison
```

Linux supplies the kernel, drivers, process isolation and device interfaces. OptyCore adds a small user-space control plane. The workflow never executes arbitrary tools. It stores a draft and reviewer comments separately; the draft remains pending until an operator approves it. See [architecture](docs/ARCHITECTURE.md), [MVP operation](docs/MVP.md), [protocol](docs/PROTOCOL.md), and [roadmap](docs/ROADMAP.md).

## Run the MVP on Linux

Python 3.12+ is required; the OptyCore runtime has no third-party Python packages. From the repository root:

```bash
export PYTHONPATH="$PWD/src"
python3 -m optycore --db ./data/optycore.sqlite3 init
python3 -m optycore hardware
python3 -m optycore --db ./data/optycore.sqlite3 task-submit \
  "Draft a concise project update" --provider fixture --model fixture \
  --idempotency-key example-task-0001
python3 -m optycore --db ./data/optycore.sqlite3 task-worker --once
python3 -m optycore --db ./data/optycore.sqlite3 task-worker --once
python3 -m optycore --db ./data/optycore.sqlite3 task-worker --once
python3 -m optycore --db ./data/optycore.sqlite3 tasks
python3 -m optycore --db ./data/optycore.sqlite3 task-show TASK_ID
python3 -m optycore --db ./data/optycore.sqlite3 task-approve TASK_ID --reviewer YOUR_NAME
```

The fixture exercises persistence and approval but performs no inference. To use a GGUF file and a local llama.cpp server, register the file, inspect its estimate, start llama.cpp on loopback, and submit with `--provider llama_cpp --endpoint http://127.0.0.1:8080 --model MODEL_ID`. A remote OpenAI-compatible origin must use HTTPS and an API key held in an `OPTYCORE_...` environment variable. The key value is never stored in SQLite. See [MVP operation](docs/MVP.md) for exact commands and limitations.

The control panel is optional. Set a random operator token of at least 32 characters in `OPTYCORE_OPERATOR_TOKEN`, run `python3 -m optycore --db ./data/optycore.sqlite3 control-serve`, and open `http://127.0.0.1:8766/`. Run `task-worker` as a separate process. The panel and API bind to Linux loopback. A Desktop client may use an SSH tunnel to a Server edition host; direct network exposure is unsupported in this MVP.

Applications use the base distribution's APT repositories. Run `python3 -m optycore app-search NAME`, inspect `python3 -m optycore app-plan PACKAGE`, then run `sudo python3 dist/optycore-os-0.0.2.pyz app-install PACKAGE --confirm`. This front end never silently elevates privileges; see [MVP operation](docs/MVP.md).

## Evaluation and release checks

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/check_release.py
```

The release gate runs the tests, builds the `.pyz` launcher and source ZIP, exercises the packaged launcher, checks SHA-256 sidecars and archive contents, and rebuilds to check byte-for-byte reproducibility. It must pass in the Ubuntu 24.04 VM before publication. The 0.0.1 agent evaluation workflow remains available; see [performance measurement](docs/PERFORMANCE.md) and [VM testing](docs/VM_TESTING.md).

## Current limits

The ISO is an amd64 development image: its live and installed-disk boots passed in one VirtualBox configuration, while updates, recovery, UEFI and physical hardware still require validation. There is no automatic quantisation, GPU scheduling, remote distributed worker, arbitrary tool execution, or claimed AI speedup. Memory placement is an estimate, not a measured ability to load a model. The remote adapter has only an OpenAI-compatible contract test until a provider is configured. A worker crash may repeat a model request after its lease expires; persisted step outputs and artifacts remain unique, but a provider could charge twice. Approval in the operator API uses one shared token and a recorded reviewer name, not individual accounts. The local CLI assumes the person with access to the SQLite file is trusted. The project is released under the [Apache License 2.0](LICENSE); downloaded models and llama.cpp binaries retain their own licences and are not distributed here. See [image build and installation](docs/IMAGE.md).

See [changelog](CHANGELOG.md) for the exact release scope and [roadmap](docs/ROADMAP.md) for the next gates.
