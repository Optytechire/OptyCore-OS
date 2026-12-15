<p align="center"><img src="assets/banner.svg" alt="OptyCore OS in blue and green" width="100%"></p>

<h1 align="center">OptyCore OS</h1>
<p align="center"><strong>Designed by AI. Built for AI. Governed by Humans.</strong></p>
<p align="center">A compact Linux foundation for local models, coordinated AI agents, and visible human decisions.</p>

## Release status

**0.0.8 Desktop candidate** adds an on-demand System Updates menu and a signed OptyCore APT channel. [Updating an installed system](docs/UPDATES.md)

**0.0.7 Desktop candidate** adds per-model CPU and accelerator calibration, detection of installed ROCm and CUDA runners, configurable context length and partial GPU layer offload. The amd64 image includes the CPU and Vulkan runtimes. ROCm and CUDA require a matching driver and runner. [Linux inference tests](docs/inference-validation-2026-12-15.md) · [Inference configuration](docs/INFERENCE.md)

**0.0.4 is a development release, not a production-ready distribution.** The amd64 live/installer image is based on Debian 13 Stable; its installable OptyCore package passed the Ubuntu 24.04 LTS VM release gate. The exact 0.0.4 ISO booted live, installed to an isolated VirtualBox disk and rebooted into the workspace. It starts a local workspace with a built-in model, task worker and offline voice transcription. A separate Server image and ARM64 image remain future work.

**0.0.5 image candidate:** The source tree now carries an OptyCore boot splash, a hidden one-second normal boot menu, a branded sign-in screen and a conventional desktop with an application menu, taskbar and file shortcuts. The fixed two-second delay before opening the workspace has been removed. A visible **By Optytech** shortcut and workspace link open the [company website](https://optytech.com/) only when selected. The candidate passed the Ubuntu package gate and booted live and from an installed VirtualBox disk. Its live-session installer launcher failed because the installer and live kernels differed, so the next candidate removes that launcher and retains the working boot-menu installer. The validated public release remains 0.0.4 until this corrected candidate passes its final gate. See [image build](docs/IMAGE.md) and [VM testing](docs/VM_TESTING.md).

**0.0.6 Desktop candidate:** A small read-only desktop graph and a workspace graph show local questions, agents, task states and pending approvals. Motion follows recent activity and running tasks. The workspace respects reduced-motion settings. The final amd64 ISO passed live and installed-disk validation in an offline BIOS VirtualBox guest. GitHub publication requires repository write access. [VM testing](docs/VM_TESTING.md)

The 0.0.6 source also separates the manually tokened control page from the single-user Desktop page, restricts dashboard Host headers, and adds a bounded reviewer-to-reviser handoff. The Debian 13 package passed 46 tests. On Debian 13 under WSL2, the physical Radeon RX 9060 XT averaged 243.59 generated tokens/s with Qwen2.5 0.5B Q4_K_M under ROCm. [Inference measurements](docs/INFERENCE.md)

| Area | Available now | Next evidence gate |
| --- | --- | --- |
| Agent orchestration | Durable planner → writer → reviewer → reviser workflow in the 0.0.6 candidate, event history, cancellation, human artifact approval; 0.0.4 adds permission-scoped home-folder proposals with a separate approval step | Stronger tool isolation, individual reviewer identities and safe retries |
| Models | GGUF v3 registry, local llama.cpp and HTTPS model adapters. The 0.0.6 image recipe adds [automatic Vulkan selection and CPU fallback](docs/INFERENCE.md) for offline chat. | Native Linux GPU and additional CPU architecture tests |
| Human interface | Lightweight Openbox desktop, local workspace with live task timeline, fixed minimisable chat, file navigation, agent setup and offline microphone transcription | Native window integration and remote Server access through secure transport |
| Applications | Graphical APT search and install preview; explicitly confirmed root-only CLI install | Narrowly scoped privileged installer with an in-panel confirmation |
| Agent improvement | Versioned prompts, repeatable evaluations, human promotion and comparison metrics from 0.0.1 | Better evaluation suites and controlled optimisation trials |
| Distribution | Reproducible Python launcher, Debian package and source archive; 0.0.4 live/installer ISO passed the VirtualBox gate | Public ISO asset delivery, updates, recovery, ARM64 and headless Server images |

## Architecture

```text
Human operator ── local workspace ── approval or cancellation
                                │
                                ▼
                     SQLite task and event store
                                │
                     unprivileged local worker
                                │
             planner → writer → reviewer → reviser
                                │
                    local llama.cpp / remote API

GGUF registry ── Linux host inventory ── CPU placement estimate
Agent versions ── evaluation queue ── measured comparison
```

Linux supplies the kernel, drivers, process isolation and device interfaces. OptyCore adds a small user-space control plane. In the image, llama.cpp, the workflow worker and the Desktop interface run as separate unprivileged user processes. The workflow never executes arbitrary tools. In the 0.0.6 candidate it stores the plan, initial draft, review and revised draft separately; the revised artifact remains pending until an operator approves it. A model agent with the `home.mkdir` capability can only queue a folder proposal; a human must approve it in the local workspace. See [Desktop operation](docs/DESKTOP.md), [architecture](docs/ARCHITECTURE.md), [MVP operation](docs/MVP.md), [protocol](docs/PROTOCOL.md), and [roadmap](docs/ROADMAP.md).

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

The fixture exercises persistence and approval but performs no inference. The Desktop image starts a small Qwen model on loopback. For a standalone package, provide a compatible llama.cpp server or a remote HTTPS provider. A remote API key is held in an `OPTYCORE_...` environment variable; its value is never stored in SQLite. See [MVP operation](docs/MVP.md) for exact commands and limitations.

The Desktop image starts the workspace at `http://127.0.0.1:8767/` at login. It uses a session token kept in the local page, checks the loopback host and rejects cross-origin requests. A standalone package may run `optycore --db ./data/optycore.sqlite3 desktop-serve` and a separate `task-worker`; the older manually tokened `control-serve` remains available. These panels bind to loopback only. Direct network exposure is unsupported.

Applications use the base distribution's APT repositories. Search and preview in the workspace, then run `sudo optycore app-install PACKAGE --confirm` after reviewing the plan. This front end never silently elevates privileges; see [Desktop operation](docs/DESKTOP.md).

## Evaluation and release checks

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/check_release.py
```

The release gate runs the tests, builds the `.pyz` launcher and source ZIP, exercises the packaged launcher, checks SHA-256 sidecars and archive contents, and rebuilds to check byte-for-byte reproducibility. It must pass in the Ubuntu 24.04 VM before publication. The 0.0.1 agent evaluation workflow remains available; see [performance measurement](docs/PERFORMANCE.md) and [VM testing](docs/VM_TESTING.md).

## Current limits

The 0.0.4 live and installed-disk VirtualBox gates passed. Version 0.0.4 limits model-proposed actions to creating a home folder after explicit approval; it does not provide general tool execution. There is no automatic quantisation, GPU scheduling, distributed worker, or claimed whole-system AI speedup. The Windows-host GPU benchmark is separate from VirtualBox, which has no compute GPU passthrough. File operations are confined to the user's home directory; graphical installation stops at a reviewed plan, while a confirmed terminal command can install an APT package. The chat is fixed inside the workspace and can be minimised, but it is not an OS-level unclosable window. Speech uses an offline multilingual tiny model and may mishear instructions; users review the transcript before sending. The offline transcription path passed with a test recording in 0.0.3; a physical microphone has not been tested. The default 0.5B model is deliberately small and not suitable for every task. A worker crash may repeat a model request. The session token is embedded in the local page and does not authenticate a person or protect against an untrusted local process. The project is [Apache-2.0](LICENSE); bundled Qwen weights are Apache-2.0 and llama.cpp/whisper.cpp retain their MIT notices. See [image build](docs/IMAGE.md) and [Desktop limitations](docs/DESKTOP.md).

See [changelog](CHANGELOG.md) for the exact release scope and [roadmap](docs/ROADMAP.md) for the next gates.
