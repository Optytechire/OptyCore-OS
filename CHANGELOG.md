# Changelog

All notable changes to OptyCore OS are recorded here. This project starts with a development release; compatibility and production readiness are not promised at this stage.

## 0.0.8 native updates development release

- Added System Updates in the desktop application menu and status, preview and apply commands in the CLI.
- Added an Optytech-signed APT channel for the OptyCore package. Debian continues to supply base system and security updates.
- The updater requires a terminal and administrator approval for installation. The live session exposes status and points users to installation.

## 0.0.7 inference development release

- Added per-model accelerator calibration for local llama.cpp, with populated-context generation measurements, a prompt-throughput guard and a retry with default GPU settings at startup.
- Desktop can select an installed AMD ROCm or NVIDIA CUDA runner before checking Vulkan. Added context length control and explicit partial GPU layer offload.
- CPU calibration now measures generation with tokens already in context, checks additional logical threads and keeps independent profiles for different models and runners.

## 0.0.6 activity graph candidate — unreleased

- Added the local inference launcher with CPU topology and quota aware thread selection, Vulkan device selection and CPU fallback. Desktop starts the launcher for the built-in model. The amd64 image recipe includes the pinned Vulkan runner, loader, Mesa drivers and graphics firmware.
- Added optional CPU calibration, which saves a per-model thread setting when it measures a repeatable gain over the default. Calibration runs on demand.

- Separated the manually configured control token from the automatically tokened Desktop page. Unauthenticated control-page requests no longer receive the operator token.
- Added loopback Host validation to the read-only evaluation dashboard.
- Added a bounded reviewer-to-reviser handoff. The final artifact now incorporates review feedback and still waits for human approval. Per-step generation budgets total 1,536 requested tokens, the same aggregate cap as the previous three 512-token stages; this does not establish a model throughput gain.
- Measured one versus two llama.cpp server threads on the one-vCPU Ubuntu development VM. One thread delivered 39.95 versus 35.21 generated tokens/s in this small CPU check, validating the image's existing `nproc`-based selection without claiming a general speedup.
- Added a small GTK desktop graph that reads the local SQLite task, chat, agent and approval records without writing to them. It animates only recent questions, agent replies and running tasks, and can sit behind normal windows.
- Added an SVG activity graph to the local workspace. It uses the existing loopback APIs and reduces motion when the OS preference requests it.
- Added the Debian GTK Cairo binding required to render the desktop activity graph. The image test now checks the binding in the guest.
- Local llama.cpp requests retry startup refusals and HTTP 503 within the request timeout so that early tasks can complete once the model is ready.
- Passed the Debian 13 package gate with 46 tests and a reproducible Debian package. On Debian 13 under WSL2, the packaged launcher served a chat request on the physical Radeon RX 9060 XT through ROCm. Four Qwen2.5 0.5B Q4_K_M runs averaged 243.59 generated tokens/s.
- Built an amd64 ISO with BIOS and UEFI boot entries through a post-build compaction step. The compact installer retains the runtime graphics firmware. See [inference documentation](docs/INFERENCE.md) for the scope of the GPU measurement.
- The final 2,143,399,936-byte ISO passed offline live boot and installation to a disposable VirtualBox disk. The installed system passed the agent workflow and approval checks, rendered the desktop graph and generated 38.16 tokens/s on one virtual CPU in one 128-token smoke run. GitHub publication remains blocked by repository write permissions. [VM testing](docs/VM_TESTING.md)

## 0.0.5 Desktop image candidate — unreleased

- Added blue and green OptyCore artwork for the boot splash, sign-in screen and desktop wallpaper.
- Configured the live and installed GRUB paths to boot the default OptyCore entry after a hidden one-second timeout. The installer and recovery options remain accessible from the boot menu when summoned deliberately.
- Added a lightweight LXPanel and PCManFM desktop with application menu, taskbar and launchers for the workspace, files, browser and terminal.
- Removed the fixed two-second login delay; the workspace opens when its loopback service becomes ready while the desktop and local model start in parallel.
- Added a visible **By Optytech** desktop shortcut, workspace link and welcome-page link to `https://optytech.com/`. The website opens only after a user click.
- Fixed live boot parameters after the first candidate reached initramfs; corrected LXPanel menu and launcher syntax and positioned shortcuts below the branded wallpaper title.
- The exact 1,580,632,064-byte candidate passed 38 Ubuntu VM tests, booted live, installed from the boot menu onto a disposable VirtualBox disk and opened the branded desktop and workspace after login. Its live-session installer launcher failed because the installer kernel was older than the live kernel. Removed that launcher from the next candidate; the boot-menu installer remains available.
- Pending: rebuild and retest the corrected ISO, verify the recovery entry, and compare startup timings under matched conditions before a speed claim or publication.

## 0.0.4 development release — 2026-12-10

### Added

- Agent capability selection at registration. The only model-proposable capability is `home.mkdir`, disabled by default for custom agents.
- Persisted folder proposals in the Desktop timeline, with separate approve/reject buttons, local OS account attribution, and a one-decision gate. Model text cannot directly create a folder through this path.
- Linux folder creation uses directory handles that refuse symlink traversal. The Desktop and bare CLI use the same installed-state database by default; `OPTYCORE_DB` and `--db` remain explicit overrides.
- Ubuntu 24.04 VM release gate: 34 tests passed; the packaged launcher, Debian package, checksums and rebuild comparison passed.
- The exact 1,551,603,712-byte ISO passed live and installed-disk VirtualBox boots, the offline agent action and workflow checks, installed-system APT refresh, package search and preview, and confirmed installation of `sl`. A three-request installed CPU check is recorded in the benchmark notes without a speedup claim.

### Limitations

- This is one bounded action, not an arbitrary tool runner or a general agent sandbox. It cannot install applications or run commands. The shared local session token is readable from the workspace page and does not authenticate an individual human or protect against an untrusted local process.
- A crash while a proposal is executing leaves it in an `executing` state for manual inspection; there is no automatic replay or recovery yet.
- The 0.0.4 ISO has only passed BIOS boot and installation in one amd64 VirtualBox configuration. GPU compute inside the guest, automatic quantisation, distributed workers, Server and ARM64 images, update rollback, UEFI and physical hardware remain future work.

## 0.0.3 development release — 2026-12-10

### Added

- Local Desktop workspace with overview, live task timeline, fixed minimisable chat, agent setup, home-folder browser, application search/preview and hardware view.
- Built-in Opty agent with explicit file, app and task commands; the image bundles a pinned Qwen2.5 0.5B Q4_K_M model and llama.cpp CPU runner for offline chat.
- Separate local inference, task worker and workspace processes started at Desktop login.
- Offline microphone transcription using FFmpeg, whisper.cpp and a pinned multilingual tiny model; recognised text is reviewed in chat before submission.
- Same-host RX 9060 XT Vulkan benchmark alongside a CPU run with the same model and llama.cpp build. This measures the Windows host, not OptyCore inside VirtualBox.
- Desktop API boundary tests for authentication, cross-origin rejection, file confinement, agent registration and speech input validation.
- The exact 1,551,595,520-byte ISO passed a live VirtualBox boot, offline model/chat/voice/workflow checks, guided installation to a disposable disk, installed-disk boot, `apt update`, package search/preview and confirmed installation of `sl`.

### Limitations

- VM validation covers BIOS boot on one amd64 VirtualBox configuration. UEFI, physical hardware, ARM64, GPU compute inside the guest, recovery and update rollback remain untested.
- The chat is fixed within the workspace, not a system-level window that survives closing the browser. The default 0.5B model cannot perform arbitrary tasks.
- Graphical APT installation still stops at a plan; root confirmation is required in a terminal. Custom agents cannot execute tools, and the three-step workflow uses one model per task.
- No Nexo Studio binaries were ported and no Rust-engine browser is bundled. The standalone `.deb` does not include model or speech assets.

## 0.0.2 — 2026-12-09

### Added

- GGUF v3 metadata registry, Linux CPU/RAM/disk inventory and conservative CPU placement estimate.
- Local llama.cpp and HTTPS OpenAI-compatible chat adapters with bounded requests and no automatic redirect or proxy use.
- Persisted planner, writer and reviewer workflow with durable events, cancellation, idempotent submission and human artifact approval.
- Loopback operator API with bearer-token access and a lightweight browser control panel.
- Ubuntu/Debian APT search, installation preview and explicitly confirmed root-only application installation.
- Debian 13 amd64 live/installer image with a light Openbox desktop, offline OptyCore welcome page and Firefox policies that disable telemetry and automatic browser updates.
- Apache License 2.0, selected by the project owner.
- Ubuntu 24.04 VM contract tests and a real Qwen2.5 0.5B Q4_K_M GGUF inference through llama.cpp. The model and binary are test inputs, not included in the repository or release packages.

### Limitations

- The live ISO and installed system boot in a one-vCPU VirtualBox VM; updates, rollback, recovery, UEFI and physical hardware still require validation. No automatic quantisation, GPU scheduling, distributed workers, tool sandbox or measured AI speed gain exists in this release.
- The memory estimate is not a load guarantee. A remote third-party provider has not been exercised with live credentials.
- Workflow leases may replay a model request after a crash. Stored steps and artifacts have unique keys; external provider charges are not exactly once.
- The operator API uses one shared token; reviewer names are recorded but are not individual authenticated identities.
- APT operations use configured system sources and the installer CLI must run as root. No graphical package catalogue or dedicated privileged helper exists.

## 0.0.1 — 2026-12-09

### Added

- Linux user-space agent control layer with versioned prompts and local SQLite state.
- Deterministic JSON evaluation suites, a loopback-only Ollama-compatible adapter, and a fixture backend for workflow tests.
- Human CLI promotion gate requiring a passing local-model evaluation.
- Durable local evaluation queue with worker leases, bounded retries, and cancellation between cases.
- Compact newline-delimited JSON protocol for trusted local agent hosts.
- Read-only mini visual engine on loopback, with run details and comparisons.
- Response-time, model token-timing, host-profile, and runner-overhead measurements.
- Dependency-free Python `.pyz` launcher, reproducible source archive, and SHA-256 sidecars.
- Alpine OpenRC worker packaging and Ubuntu 24.04 LTS virtual-machine release validation.

### Limitations

- This is a Linux user-space foundation, not a complete distribution or a replacement kernel.
- Remote models, automatic quantization, hardware-aware scheduling, Desktop and Server editions, authenticated approvals, and distributed workers are not implemented.
- Text matching does not establish general model quality or safety. No real-model performance gain is claimed.
- The local protocol is unauthenticated and must be exposed only to trusted processes. Reviewer names are not authenticated.
- Cancellation is checked between cases and cannot interrupt a model request already in progress.
- No licence has been selected for this repository; public visibility alone does not grant reuse rights.
