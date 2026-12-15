# 0.0.2 MVP operation

## Base and editions

Ubuntu 24.04 LTS is the development and release-test base. Debian Stable remains a viable alternative because the runtime needs Python 3.12+, SQLite, standard Linux interfaces and, for application installation, APT. The MVP runs on an existing Linux installation. A bootable OptyCore Desktop or Server image has not been built. Both planned editions will use the same control and policy core; Desktop will add a small human interface and Server will run headlessly.

## Model path

Register a local GGUF v3 file already present on disk:

```bash
export PYTHONPATH="$PWD/src"
python3 -m optycore --db ./data/optycore.sqlite3 model-register qwen-small /models/qwen.gguf
python3 -m optycore --db ./data/optycore.sqlite3 model-plan qwen-small --context 2048 --sessions 1
```

Registration reads bounded metadata and stores an absolute path, selected fields and file size. It does not copy, execute, hash or validate the full model tensor payload. `model-plan` recomputes metadata and compares size/architecture, then estimates FP16 KV cache, weight bytes, 30% runtime overhead and a 512 MiB host reserve. Its `fits_estimate` result is a planning hint, not a guarantee of loadability, quality or speed. The CPU backend is the only recommendation in this release. GPU device nodes are inventory hints; no GPU backend is claimed.

To serve a model, install a compatible llama.cpp server separately and bind it to Linux loopback. A typical invocation is:

```bash
llama-server -m /models/qwen.gguf --host 127.0.0.1 --port 8088 -c 2048
```

OptyCore calls its OpenAI-compatible `/v1/chat/completions` endpoint with bounded messages, 512 maximum generated tokens, a 30-second timeout, no redirects and no proxy. The model identifier passed to OptyCore must be accepted by the running server. OptyCore does not start or sandbox llama.cpp itself yet.

## Supervised agent workflow

```bash
python3 -m optycore --db ./data/optycore.sqlite3 task-submit \
  "Draft a short status report" --provider llama_cpp --endpoint http://127.0.0.1:8088 \
  --model qwen.gguf --idempotency-key report-2026-12-09-001
python3 -m optycore --db ./data/optycore.sqlite3 task-worker
```

In the 0.0.6 candidate, the worker persists planner, writer, reviewer and reviser messages as separate steps. The reviewer sees the plan and initial draft; the reviser sees the plan, draft and review. Long handoffs are marked as truncated to stay within the provider message limit. The final revised output is the artifact pending human approval, and all four messages remain visible in `task-show`. Per-step output budgets are 256, 512, 256 and 512 tokens, respectively; this limits requested output but does not increase model token generation speed. `task-approve TASK_ID --reviewer NAME` records local approval. `task-cancel TASK_ID` stops later steps. Cancellation cannot interrupt an in-flight model request. The worker has no arbitrary tool execution or external side effects. An expired lease can replay a model request after a crash; stored step outputs and artifacts have unique keys, but a provider might bill twice.

For a remote provider, use `--provider openai_compatible --endpoint https://provider.example --api-key-env OPTYCORE_REMOTE_API_KEY`. Export the actual key only into the worker's environment. The database stores the variable **name**, never its value. Remote use sends task content to the selected provider and requires the operator to accept that provider's data policy. This adapter has a contract test but no live third-party provider validation in this release.

## Human control panel

Create a random token of at least 32 characters and put it in `OPTYCORE_OPERATOR_TOKEN` for the process. Start `control-serve` on the same machine as the database, then open `http://127.0.0.1:8766/` in a browser. Enter the token into the page; it stays in page memory. The API requires `Authorization: Bearer <token>` for task data, submission, approval and cancellation. The page polls every two seconds. Run `task-worker` in another process. Keep the token secret and protect the SQLite file with local account permissions. The panel binds to loopback only. For a remote Server host, use an SSH tunnel to that loopback port; do not expose this MVP API directly to a network.

This is one shared operator token with self-reported reviewer names, not an individual account or role system. No remote assets, analytics or telemetry are loaded by the panel.

## Application installation

The Linux base keeps its native package manager. OptyCore adds a small APT front end for Ubuntu/Debian:

```bash
python3 -m optycore app-search image
python3 -m optycore app-plan gimp
sudo python3 dist/optycore-os-0.0.2.pyz app-install gimp --confirm
```

`app-plan` uses APT simulation and shows dependencies before changes. `app-install` accepts only a valid package name, requires an explicit `--confirm`, and runs only as root; it does not silently elevate. It uses configured APT sources and installs without recommended extras to keep the image compact. The Ubuntu VM validated search, preview and installation of `libgomp1`. A graphical catalogue and an isolated privileged installation service are next steps. Package installation still executes distribution maintainer scripts with root privilege; the operator should review the source and plan. Application management is unrelated to the agent workflow and cannot be invoked by an agent.

## Release discipline and known gaps

`scripts/check_release.py` is the package release gate. It runs tests, package smoke, archive checks, SHA-256 verification and a second reproducibility build on Ubuntu 24.04. The first amd64 image separately passed a live boot, disk install and reboot in VirtualBox. Update and rollback gates remain. No automatic quantisation, GPU scheduling, distributed workers, tool sandbox, individual operator identity, automatic updater or claimed AI performance gain is included in 0.0.2.
