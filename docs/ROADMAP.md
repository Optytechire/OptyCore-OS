# Development roadmap

Version 0.0.1 established the Linux user-space foundation. Version 0.0.2 added a model and workflow slice; 0.0.3 and 0.0.4 passed live and installed Desktop VM tests. Version 0.0.4 adds a bounded, reviewed agent action path and aligns the installed Desktop and CLI state database. Each feature requires an isolated VM test and a documented limitation before release.

## Phase 1 — Local Linux foundation (implemented)

Agent and prompt versions, deterministic evaluation suites, local model adapter, SQLite results, explicit promotion decisions, optional local dashboard, and a compact stdio protocol for agents. Acceptance: the release gate passes in an isolated Ubuntu 24.04 LTS VM; the runtime also has prior Alpine x86-64 and ARM64 VM test evidence; failed and fixture evaluations cannot promote an agent.

The evaluator now records local model token timing and runner overhead, and compares repeated runs on the same workload. This provides a baseline for performance work; no model-speed improvement is claimed from the instrumentation alone.

## Phase 2 — Bounded worker execution (in progress)

The local queue now persists jobs in SQLite, uses worker leases, limits attempts, and supports cancellation between test cases. The Alpine VM starts a worker at boot. Next: per-task resource limits, trace identifiers, interrupted-run reconciliation, and fault-injection tests across a VM reboot. Acceptance: a worker crash does not lose a job or cause an unrecorded duplicate promotion.

## Phase 3 — Agent tools and human governance

A persisted planner → writer → reviewer workflow, durable event history, cancellation and human draft approval now exist. The 0.0.6 candidate adds a reviser that receives the review and prepares the artifact for human approval, with bounded handoff context and per-step generation budgets. Version 0.0.4 begins per-agent capabilities with one reviewed `home.mkdir` action; denied and repeated requests cannot execute. The 0.0.4 live and installed VMs passed the approval and replay checks. Next build an isolated tool runner, individual reviewer identities, narrower approval scopes and crash recovery for interrupted actions. The mini visual engine should show tool evidence, comparisons and decisions. Acceptance: unauthorized work is denied before execution and every privileged action is attributable to an authenticated reviewer.

## Phase 4 — Distributed processing

Add remote workers only after local execution and isolation are reliable. Define worker identity, secure transport, data placement rules, scheduling, and failure recovery. Acceptance: tasks can move between approved workers while keeping policy, provenance, and results intact.

## Phase 5 — Linux image (development VMs started)

Alpine x86-64 and ARM64 development VMs boot from disk and run the compact worker as an OpenRC service. A Debian 13 amd64 OptyCore Desktop development ISO now boots live, installs to a virtual disk and reboots into its lightweight desktop. The installer remains Debian-branded. Future image gates include snapshot-pinned reproducibility, first-boot identity, updates, rollback, recovery, UEFI and physical hardware. Build and validate x86-64 and ARM64 images independently; no single binary image can cover every CPU and device. Kernel changes should be considered only where a measured requirement cannot be met through Linux interfaces.

## Phase 6 — Model and hardware management

GGUF v3 metadata registration, Linux host inventory, conservative CPU memory estimates, a local llama.cpp chat adapter and an HTTPS OpenAI-compatible adapter are in 0.0.2. Benchmark representative local models on supported hardware. Add measured placement and memory budgets before attempting automatic quantisation. Remote providers require opt-in credentials, data handling rules and auditable routing. Acceptance: model selection and any quantisation preserve defined quality thresholds while improving a measured resource or latency goal on the target machine.

## Phase 7 — Desktop and Server editions

Version 0.0.3 added a local workspace with chat, live tasks, agents, home files, application previews, hardware view and offline microphone transcription; its live and installed ISO gates passed. Version 0.0.4 adds the reviewed action queue and a shared installed-state database for terminal commands. Next: a native windowed chat that survives browser closure, accessible keyboard and screen-reader testing, a headless Server edition, secure Desktop-to-Server connection and update recovery. Both editions must share policy and audit rules. Acceptance: each edition boots from a reproducible Linux image, recovers from interrupted updates, and passes hardware and accessibility tests.

## Phase 8 — Easy application installation

Version 0.0.2 added APT search, installation preview and explicitly confirmed root-only installation on Ubuntu/Debian. Version 0.0.3 exposed search and preview in the workspace. Next create a narrowly scoped privileged service with package source, dependency and disk impact visible before approval. Agents must never gain implicit install rights. Acceptance: a human can install and remove a named package in a fresh VM while an unprivileged or unauthenticated request is rejected.

## Phase 9 — Native creative tools and browser options

Identify selected Nexo Studio components by source, licence and Linux compatibility before porting them; the installed Windows package alone is not a Linux source tree. Start with a native document or file tool and preserve third-party notices. Evaluate the Rust-based Servo browser as an optional component only after security, site compatibility, accessibility and update tests. Firefox ESR remains the validated image browser for now.

This roadmap is a sequence of evidence gates, not a delivery schedule. The first amd64 Desktop development ISO passed a VirtualBox boot and install test; a headless Server image, ARM64 image, production readiness and measured optimisation remain separate gates.
