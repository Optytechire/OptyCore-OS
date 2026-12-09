# Development roadmap

Version 0.0.1 is the first published Linux user-space foundation. Each subsequent feature requires an isolated VM test and a documented limitation before release.

## Phase 1 — Local Linux foundation (implemented)

Agent and prompt versions, deterministic evaluation suites, local model adapter, SQLite results, explicit promotion decisions, optional local dashboard, and a compact stdio protocol for agents. Acceptance: the release gate passes in an isolated Ubuntu 24.04 LTS VM; the runtime also has prior Alpine x86-64 and ARM64 VM test evidence; failed and fixture evaluations cannot promote an agent.

The evaluator now records local model token timing and runner overhead, and compares repeated runs on the same workload. This provides a baseline for performance work; no model-speed improvement is claimed from the instrumentation alone.

## Phase 2 — Bounded worker execution (in progress)

The local queue now persists jobs in SQLite, uses worker leases, limits attempts, and supports cancellation between test cases. The Alpine VM starts a worker at boot. Next: per-task resource limits, trace identifiers, interrupted-run reconciliation, and fault-injection tests across a VM reboot. Acceptance: a worker crash does not lose a job or cause an unrecorded duplicate promotion.

## Phase 3 — Agent tools and human governance

Define per-agent capabilities, an isolated tool runner, authenticated reviewer identities, approval scopes, and a complete audit trail. The mini visual engine should show tool calls, evidence, comparisons, and decisions. Acceptance: unauthorized work is denied before execution and every privileged action is attributable to a reviewer.

## Phase 4 — Distributed processing

Add remote workers only after local execution and isolation are reliable. Define worker identity, secure transport, data placement rules, scheduling, and failure recovery. Acceptance: tasks can move between approved workers while keeping policy, provenance, and results intact.

## Phase 5 — Linux image (development VMs started)

Alpine x86-64 and ARM64 development VMs now boot from disk and run the compact worker as an OpenRC service. A release image still needs reproducible construction, first-boot identity, updates, rollback, recovery, and hardware validation. Build and validate x86-64 and ARM64 images independently; no single binary image can cover every CPU and device. Kernel changes should be considered only where a measured requirement cannot be met through Linux interfaces.

## Phase 6 — Model and hardware management

Benchmark representative local models on supported hardware. Add explicit model placement and memory budgets before attempting automatic quantization. Remote providers require opt-in credentials, data handling rules, and auditable routing. Acceptance: model selection and any quantization preserve defined quality thresholds while improving a measured resource or latency goal on the target machine.

## Phase 7 — Desktop and Server editions

Build a minimal Desktop interface for local human review and a headless Server edition for managed workloads. Both editions must share the same policy and audit model. Acceptance: each edition boots from a reproducible Linux image, recovers from interrupted updates, and passes its own hardware and accessibility tests.

This roadmap is a sequence of evidence gates, not a delivery schedule. Version 0.0.1 implements only the local foundation described above.
