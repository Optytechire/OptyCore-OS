# Changelog

All notable changes to OptyCore OS are recorded here. This project starts with a development release; compatibility and production readiness are not promised at this stage.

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
