# Changelog

All notable changes to OptyCore OS are recorded here. This project starts with a development release; compatibility and production readiness are not promised at this stage.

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
