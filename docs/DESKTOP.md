# OptyCore Desktop — 0.0.4 development release

## Activity graph candidate

The next source candidate starts a small GTK graph from the desktop session. It reads only the current account's SQLite activity and shows recent questions, agents, task states and pending approvals. Recent questions and running tasks animate; idle history stays still. The graph runs as an ordinary low-stacked window, so it remains visible when the browser is minimised and can be covered by an application. The same events appear in an SVG graph on the workspace overview. No activity is sent to Optytech or a remote service. This feature still needs a live and installed VM visual test before release.

## Unreleased shell changes

The 0.0.5 image candidate adds an OptyCore wallpaper, desktop shortcuts and a bottom panel with an application menu, running-window buttons and quick launchers. The **By Optytech** shortcut and workspace footer open the company website only when clicked. The local workspace still opens in Firefox; it remains a browser window that can be minimised to reveal the desktop. The session starts the panel and file manager immediately, starts the local services in parallel, and opens Firefox when the workspace is listening. These source changes are awaiting a final live and installed VM test and are not present in the validated 0.0.4 ISO.

## First boot

The Debian 13 amd64 image starts Openbox, a per-user OptyCore task worker, a loopback-only Desktop workspace and a local llama.cpp server. Firefox ESR opens the workspace at `http://127.0.0.1:8767/`. The OptyCore Workspace application entry opens it again after the browser is closed. The chat has no close control inside the page and can be minimised; closing the browser window is still possible.

The image includes Qwen2.5 0.5B Instruct GGUF Q4_K_M as a small offline default model. The candidate selects a compatible Vulkan device when available and falls back to CPU. See [local inference](INFERENCE.md) for settings. The built-in **Opty** agent can answer ordinary questions through that model and handle a limited set of explicit local commands: `/help`, `/tasks`, `/files`, `/mkdir NAME`, `/suggest mkdir NAME`, `/app search QUERY`, `/app plan PACKAGE` and `/task INSTRUCTION`. `dir`, `ls`, `md NAME` and `winget search/show` are familiar aliases. `/mkdir` directly performs a request typed by the local human; `/suggest mkdir` only queues a proposal. Model-generated text has no direct shell, APT or network access.

The Agents view registers additional local llama.cpp or HTTPS OpenAI-compatible chat agents. A remote agent references an `OPTYCORE_...` environment variable rather than storing its key. These agents can coexist and answer through the chat selector. A new agent has no tool proposal capability by default. A human can enable `home.mkdir` when registering it; a model response with the exact structured folder proposal then appears in **Live tasks → Agent action proposals**. Approve or reject it there. Approval runs only the named home-folder operation, records the local OS account, and cannot be repeated. The 0.0.6 candidate's planner → writer → reviewer → reviser workflow is the supervised agent path; it still uses one provider/model per task. Per-step model routing and general delegated tool execution remain future gates.

The Tasks view shows a persisted event timeline, step outputs, the draft and reviewer comments. The worker runs separately from the page. A human can cancel a queued/running task or approve a completed draft. Reopening the browser reconstructs the timeline from SQLite.

## Voice, files and applications

The Voice button records up to 20 seconds using browser microphone permission. The recording goes only to the loopback workspace. FFmpeg converts it locally, and a bundled whisper.cpp runner with the multilingual `ggml-tiny.bin` model creates a transcript. The transcript appears in the chat input for human review; recording never directly executes a command. No speech recording or transcript is sent to a remote service by this pipeline. Recognition accuracy depends on the microphone, language, accent and model; test critical commands before relying on them.

The Files view browses the current user's home directory and creates folders there. It excludes symlinks and denies paths that resolve outside home. On Linux, folder creation opens each directory without following symlinks before it creates a child. It does not read or edit file content yet. PCManFM remains available as a conventional graphical file manager.

The Applications view searches configured Debian APT sources and shows a simulated install plan. A fresh installed system needs `sudo apt update` once while online to load the Debian package catalogue; the image configures signed Stable, updates and security sources. Installation requires the user to run `sudo optycore app-install PACKAGE --confirm` in the terminal after review. The chat and any configured model cannot silently elevate privileges.

## Package and image differences

The standalone `.deb` supplies the workspace code but does not bundle model weights, llama.cpp, whisper.cpp or FFmpeg. `desktop-serve` still works; offline chat and voice report unavailable until their local engines are installed. The live/installer image includes these pinned components. The build verifies SHA-256 before copying them into the image; their upstream licences are included in `/usr/share/doc/optycore-os/`.

The automatic Desktop workspace checks a random token in each API request, accepts only loopback Host headers and rejects cross-origin requests. Action decisions reject client-supplied reviewer names and record the OS account running the workspace. The automatic Desktop token is embedded in its local page, so another process able to reach that loopback port can retrieve it. It blocks cross-site browser requests but does not authenticate a local human. This is a single-user development session, not a multi-user security boundary. The separate manually tokened `control-serve` page requires the operator to enter its secret and does not embed it. Do not rely on the automatic Desktop approval path when untrusted local accounts or processes share a machine. The model endpoint is also loopback only. Direct access from another machine is unsupported.

The installed Desktop and its terminal CLI now use `$HOME/.local/share/optycore/state.sqlite3` by default. `OPTYCORE_DB` or `--db` still selects another database. Firefox may reopen a session-restore tab after a reboot, alongside the workspace tab; this remains a usability issue.

Firefox ESR is the default browser because the local panel works in the tested VM. The offline audio upload and transcription path passed with a sample recording; live microphone capture still needs a device test. [Servo](https://doc.servo.org/) is a Rust web engine worth evaluating for a future optional browser, but its integration and site compatibility have not passed this release gate. No Servo package is included.

The installed Windows Nexo Studio package lists Word, PDF, Photo, Sound and other studios, but this project does not contain their Linux source or a tested port. No Nexo binary or proprietary data is copied into OptyCore. Native document, image and audio tools can be developed after selecting concrete components, checking their source/licences and defining Linux tests.
