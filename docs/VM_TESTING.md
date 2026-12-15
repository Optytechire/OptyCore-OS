# Virtual-machine validation

## 0.0.6 Desktop candidate

The Debian 13 build passed 46 tests and package reproducibility checks. The first compact ISO was 2,141,859,840 bytes with SHA-256 `ee793324230d6c5f4cef6842b584b2767a62b34e98fe726c1d2612f5c1a67723`. A one-vCPU, 4 GiB BIOS VirtualBox guest with VBoxSVGA and three SATA ports showed the OptyCore boot splash and opened the local workspace. The initial wider SATA configuration stalled in guest storage discovery.

The first workflow submission returned HTTP 503 during the model's startup. After the model became ready, the live functional gate passed, including the four-stage workflow, folder approval and replay handling, voice asset availability and shared CLI state. The live CPU runner generated 128 tokens at 44.11 tokens/s. The source now retries HTTP 503 and refused connections on the local llama.cpp path within the configured request timeout. The regression test exercises a local server that replies with HTTP 503 before returning a successful completion.

The final 2,143,399,936-byte ISO has SHA-256 `0faa3bf8cdcc0a12516615d7516de7954569582608a5b63981f28e5a82695456`. It includes the Debian GTK Cairo binding that fixed the blank graph panel. The exact image passed the live gate and installed offline to a fresh virtual disk via Debian Installer. With the installer ISO ejected, the virtual disk booted, accepted the test-account login and passed the same gate on ext4. The graph displayed an active question and a workflow awaiting approval. The installed CPU runner generated 128 tokens at 38.16 tokens/s. The kernel and userspace portions of one installed boot took 7.937 seconds.

The physical Radeon RX 9060 XT was tested separately under Debian 13 on WSL2 with ROCm. That result covers the physical GPU through WSL2. [Inference measurements](INFERENCE.md)

## 0.0.5 boot and desktop candidate — exact ISO and installed system

The first complete source archive passed 38 tests, packaged launcher and Debian-package checks, checksums and same-platform rebuild comparison in the Ubuntu 24.04 release VM. Its exact 1,580,632,064-byte ISO had SHA-256 `243e0ee1e719b1026a285404cd8ba67929a082b903fc61d8f9cdf1ac77779001`, verified after transfer. In a one-vCPU, 4 GiB VirtualBox VM using VBoxSVGA, it showed the branded boot splash, booted live, opened the local workspace, responded from the loopback model server, and displayed the panel, shortcuts and **By Optytech** link. The launcher command opened the real company website in the live Firefox session. The normal GRUB menu stayed hidden; holding Shift exposed the live, failsafe and installer choices.

The boot-menu **Start installer** path completed guided installation onto the VM's only disposable 22.5 GB virtual disk. After the ISO was ejected, the installed system booted from that disk, showed the branded LightDM screen, accepted the test-account login, and opened the desktop and workspace. Its home Desktop contained `By-Optytech.desktop` with `Exec=firefox-esr --new-tab https://optytech.com/`. The installed CLI reported version 0.0.5. `systemd-analyze time` reported 15.678 s kernel + 8.951 s userspace = 24.629 s; the live session reported 14.704 s kernel + 8.101 s userspace = 22.806 s. These are individual boot observations, not a matched speed comparison.

The live-session installer launcher failed because the live kernel was `6.12.121+deb13-amd64` while the installer kernel was `6.12.117+deb13-amd64`. The boot-menu installer succeeded with the same ISO. The source now omits `debian-installer-launcher` so this failing desktop entry is not advertised, while retaining the boot-menu installer. Rebuild and retest that corrected source before publication. The exact candidate has not yet repeated the full installed agent, voice and APT regression suite or measured recovery, UEFI or guest GPU compute.

The first candidate build stopped before ISO creation because the Windows-generated source archive exported the Plymouth hook with CRLF line endings; Linux could not execute its shebang. The source now pins LF for this hook, and a source test checks it. This failure is retained here as a packaging limitation discovered during validation.

A direct retry also failed: live-build had restored a bootstrap-only chroot but retained package-install stage markers, leaving Plymouth and the desktop packages absent. `image/build.sh` now calls `lb clean --all` inside its dedicated candidate build directory before a retry, preserving the package download cache while rebuilding all derived stages. This failure is also retained in the build log.

The first completed candidate ISO reached an initramfs recovery shell in the disposable VirtualBox VM. Its kernel command line had `quiet splash` but omitted `boot=live components`: setting `--bootappend-live` had replaced live-build's defaults. The build script now preserves those required live parameters, and a source regression test checks them. The failed ISO is not a release artifact.

The corrected candidate booted live and opened the local workspace, but its first Desktop screenshot showed an empty bottom panel. The live session log reported that LXPanel could not create a menu item; one-line menu and launcher entries did not retain their values. The panel source now uses multiline entries. Injecting that exact panel file into the live guest and restarting LXPanel showed a working menu, launchers, taskbar and clock. Injecting the new PCManFM icon positions placed shortcuts below the wallpaper title. A final exact-ISO and installed-image retest is still required.

With VirtualBox VMSVGA, the kernel logged a vmwgfx graphics warning and the Plymouth splash was not visible. The same candidate with VBoxSVGA showed the OptyCore logo splash at 30 seconds; the final image gate will use this tested controller and record VMSVGA as a compatibility limitation.

## 0.0.4 development release — exact ISO and installed system

- The updated source archive passed all 34 Python tests, packaged launcher smoke, Debian package checks, SHA-256 sidecars and same-platform rebuild comparison in the isolated Ubuntu 24.04.5 release VM.
- The exact Debian 13 amd64 ISO is 1,551,603,712 bytes. Its SHA-256 is `86cd8c90408d74fd0753f25c921eb51902de24af4f7944fbb41421affbe33622`, verified after transfer from the build VM. The image is a local release artifact; public binary distribution requires a separate upload.
- In a one-vCPU, 4 GiB VirtualBox VM, that ISO booted live and opened a single-tab OptyCore Workspace. A read-only auxiliary test disc provided the test script; no host directory was shared. The live script verified the bundled model and speech assets, workspace, a pending `home.mkdir` proposal, denial of an invalid token and reviewer spoof, one approved folder creation, replay denial, a real llama.cpp planner → writer → reviewer workflow awaiting human approval, and Desktop/CLI use of the same installed-state database.
- The auxiliary disc was detached before installation. Debian's guided installer completed on the disposable 21 GB `/dev/sda` virtual disk. After the installation ISO was ejected, the VM booted from that disk, accepted the VM test account's login and opened the OptyCore Workspace. The same read-only test script passed on the installed system.
- On the installed system, `sudo apt-get update -qq` completed, `optycore app-search sl` returned package results, `optycore app-plan sl` simulated the installation, and `sudo optycore app-install sl --confirm` installed `sl` successfully. The action-approval test used an unprivileged home-folder creation and did not grant the agent APT or shell access.
- A three-request CPU check on the final installed image measured 112.37 ± 0.85 prompt tokens/s and 38.95 ± 0.35 generated tokens/s. This closely matched the separate 0.0.3 VM check but does not establish an improvement. See [benchmarks](BENCHMARKS.md).
- The 0.0.4 tests did not measure guest GPU compute, real microphone capture, UEFI boot, ARM64, physical hardware, update rollback, a headless Server edition or public ISO download. The Windows-host GPU figures in [benchmarks](BENCHMARKS.md) are not OptyCore guest GPU results.

## 0.0.3 development release — package, image and local engines

- The updated source archive ran all 30 Python tests in the isolated Ubuntu 24.04.5 release VM. The `.pyz` smoke test, source/package checksums and second-build reproducibility check passed. The 0.0.3 Debian package was built from that archive.
- The pinned llama.cpp `b13132` Ubuntu x64 CPU binary loaded the Qwen2.5 0.5B Q4_K_M model on VM loopback. The built-in Opty chat returned a greeting; `/task` completed planner, writer and reviewer inference and reached `awaiting_approval` without executing tools.
- The pinned multilingual whisper.cpp `b5907` runner and tiny model transcribed the upstream JFK sample WAV in the Ubuntu VM. In the exact corrected live ISO, a test recording passed FFmpeg conversion, offline transcription and insertion into the local chat path. Physical microphone capture remains untested.
- The RX 9060 XT Vulkan benchmark ran on the Windows host, outside this VM; see [benchmarks](BENCHMARKS.md). The VM has no compute GPU passthrough.

## 0.0.3 corrected Debian 13 amd64 image

- The corrected 1,551,595,520-byte ISO has SHA-256 `0168847c38762ca620ef16747762901acd85a19986b751882b28c1d97df74ab0`. The SHA-256 matched after transfer from the Ubuntu build VM to the Windows host.
- The exact file booted in an isolated VirtualBox VM with one vCPU, 4 GiB RAM and a 21 GB disposable virtual disk. The Openbox session opened the OptyCore Workspace without a remote account. A read-only auxiliary test disc supplied only a test script and sample audio.
- The live self-test passed package and offline assets, local model chat and agent actions, home-folder creation, FFmpeg/whisper.cpp transcription, and a persisted planner → writer → reviewer task awaiting human approval.
- The auxiliary disc was detached before installation. Debian's guided installer completed on the VM's only disk, `/dev/sda`. After detaching the installation ISO, the VM booted its installed system, accepted the test user's login and opened the OptyCore Workspace.
- The installed system reported `optycore 0.0.3`, active `lightdm`, the bundled model and runner, and a healthy local llama.cpp server. Its CD-ROM source was disabled and its signed Debian Stable, updates and security sources were present. `sudo apt update` completed without errors. `optycore app-search abiword` found a package, `optycore app-plan abiword` completed, and `sudo optycore app-install sl --confirm` installed `sl` successfully in the VM.
- The first 0.0.3 candidate installed but did not configure online package sources. It was not published. The corrected ISO adds Debian Deb822 sources and an installer preseed, and passed the installed-system APT gate above.
- Evidence screenshots are kept in the project outputs directory. BIOS boot on this VM, one local model and the sample audio path are validated. UEFI, physical hardware, ARM64, guest GPU compute, microphone capture, rollback and recovery are separate gates.

### Follow-up installed-system checks

- After a clean shutdown and reboot from the virtual disk, the workspace reopened and the installed `sl` package remained present. The same read-only test disc passed package/assets, local chat and folder actions, offline sample transcription, and a real planner → writer → reviewer task awaiting approval on the installed system.
- After another reboot, the folder created through Opty chat and the pending task remained in the user's home directory and Desktop SQLite database. A second local llama.cpp agent registered, answered a prompt and appeared beside Opty in the workspace. Its chat history was visible after refresh.
- On the installed system, both the workspace and model server listened only on `127.0.0.1`. An API request without a token returned HTTP 401; a request with an untrusted Origin returned HTTP 403.
- A three-request CPU check on the installed image measured 112.25 ± 0.47 prompt tokens/s and 39.13 ± 0.69 generated tokens/s through the bundled model server. See [benchmarks](BENCHMARKS.md). A single idle snapshot showed about 3.0 GiB available in the 4 GiB VM and about 628 MiB resident memory for the model server. These observations are not a system performance claim.
- Two usability issues remain: `optycore tasks` without `--db` uses the standalone CLI database rather than the Desktop database, and Firefox may show a session-restore tab beside the workspace after reboot. Use `optycore --db "$HOME/.local/share/optycore/state.sqlite3" tasks` for Desktop tasks. Neither issue prevented the workflow or persistence checks.

## Host and isolation

The development host has an AMD Ryzen 5 7600X with 6 cores and 12 logical threads, approximately 31 GB of RAM, hardware virtualization enabled in firmware, and an AMD Radeon RX 9060 XT. VirtualBox 7.2.6 is installed. No host partition or personal directory is attached to the OptyCore VM. Its virtual disk, configuration, SSH key, and cloud-init seed remain in a Git-ignored work directory on E:. Clipboard, drag-and-drop, and shared folders are disabled.

The Ubuntu VM uses NAT networking. Its SSH port is forwarded to `127.0.0.1` on the host, so the guest management port is not exposed to the LAN. The guest uses a dedicated development account and key-only SSH. The private key and VM disk are not part of the source archive or Git repository.

## Ubuntu 24.04 LTS release VM

- Base: Canonical's [released Ubuntu 24.04 cloud OVA](https://cloud-images.ubuntu.com/releases/noble/release/ubuntu-24.04-server-cloudimg-amd64.ova), published 17 October 2026. SHA-256: `ce599f89777c6eaa1a3156698f004b7938dcc16680132d5f10da1269770e74a2`, checked against Canonical's [SHA256SUMS](https://cloud-images.ubuntu.com/releases/noble/release/SHA256SUMS).
- Guest report: Ubuntu 24.04.5 LTS, Linux x86-64, Python 3.12.3, cloud-init status `done`.
- Allocation: 1 vCPU, 4 GB RAM, 10 GB virtual disk. Storage is dynamically allocated on E:.
- Tests: 19 unit tests passed with `ResourceWarning` treated as an error. The packaged launcher smoke test passed agent creation, repeated fixture evaluation, metrics, queue processing, and the stdio agent protocol.
- Release checks: launcher version `0.0.1`, SHA-256 sidecars, source archive exclusion of VM/state files, and identical hashes across two consecutive builds all passed. The Ubuntu guest produced the same artifact hashes as the first Linux development run.

The release gate is `python3 scripts/check_release.py` from a Linux checkout. It must pass inside the Ubuntu VM before a version is published.

## Previous cross-architecture development tests

Earlier Alpine Linux 3.25 development VMs booted from separate x86-64 VirtualBox and ARM64 QEMU disks. Their 19-test suites passed, and their unprivileged OpenRC workers restarted after reboot and processed queued fixture jobs. These are development VMs with local test credentials, not distributable images. The 0.0.1 source package uses the same runtime logic with a corrected version number and release tooling; the Ubuntu VM was its release-validation target.

## 0.0.2 Ubuntu 24.04 MVP checks

- The Ubuntu 24.04.5 x86-64 guest remained isolated on the same E:-backed virtual disk. No Windows setting, personal directory or host partition was changed.
- All 26 Python tests passed with `ResourceWarning` treated as an error. The packaged `.pyz` smoke test passed the legacy evaluation and queue path plus the new persisted workflow and human approval path.
- A GGUF v3 Qwen2.5 0.5B Q4_K_M file from the [official model repository](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF), pinned to revision `9217f5db79a29953eb74d5343926648285ec7e67`, was parsed and registered. SHA-256 of the test file: `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`.
- The [official llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13115) Ubuntu x64 CPU binary loaded that model on VM loopback. Three real chat calls completed the planner, writer and reviewer steps, leaving the draft awaiting human approval. The server process showed approximately 603 MiB resident memory after loading; this is one observation, not a benchmark. The binary and model stayed inside the development VM and are not shipped.
- The APT front end searched for `libgomp1`, displayed an installation simulation, and installed it in the VM with explicit confirmation. This library was required by the test llama.cpp binary. Windows packages and settings were not changed.
- The VM has one vCPU and no GPU passthrough. This validates CPU functionality, not a speed improvement. The separate live ISO benchmark is recorded in [benchmarks](BENCHMARKS.md).

## 0.0.2 Debian 13 amd64 image checks

- The ISO was built in the Ubuntu 24.04.5 release VM using Debian 13 Stable signed archives and `live-build 20250505+deb13u1`. Its SHA-256 is `06143f7e91b25c54454e3f71f518ec64e914292bda9992ae169c9efae0ba66e8`; the image is approximately 874 MiB. The [package manifest](../image/debian13-amd64-packages.txt) includes `optycore-os 0.0.2`, `user-setup 1.107`, Firefox ESR 153.9 and the Debian 6.12.121 kernel.
- The first image reached the live login screen but failed to create the account because `user-setup` was omitted when APT recommendations were disabled. This failed image was not released. Adding `user-setup` explicitly produced a live session with automatic login, the OptyCore welcome screen and a working `optycore --version` and `optycore hardware` CLI.
- The corrected core image completed Debian's text-mode live installer onto a dedicated 16.8 GB VirtualBox disk on E:, rebooted through GRUB, accepted the newly created user credentials, opened the OptyCore welcome page, and reported `optycore-os 0.0.2` via `dpkg-query`.
- The final ISO added Firefox enterprise policies to disable telemetry, studies, remote improvements, browser auto-updates and first-run pages. That exact ISO booted to the clean single-tab welcome screen. The live CLI confirmed `optycore 0.0.2` and the policy file. A three-repetition Qwen2.5 0.5B Q4_K_M `llama-bench` run completed from a separate read-only test disc; the model and binary are not shipped. The [raw benchmark](../benchmarks/debian13-live-qwen05b-cpu.json) and its limits are documented separately.
- The exact final ISO also completed the guided installer onto the same disposable 16.8 GB virtual disk. It rebooted from that disk, accepted the newly created user's credentials, opened the clean OptyCore welcome page, reported `optycore 0.0.2` and `optycore-os 0.0.2`, and retained the Firefox telemetry and update policies. UEFI boot, ARM64, GPU passthrough, rollback, recovery and physical hardware have not been tested.

## Limits found

- VirtualBox could not obtain AMD-V directly while the Windows hypervisor was active, so it used its native execution fallback. The first two-vCPU Ubuntu boot showed a guest soft lockup. A one-vCPU configuration with KVM paravirtualization booted and passed the release gate. Disabling paravirtualization caused a guest IO-APIC timer panic. No Windows virtualization setting was changed.
- The VM has no GPU passthrough. One real local-model workflow was exercised, but no comparative throughput, GPU scheduling, or quantisation-quality benchmark has passed yet.
- The current SQLite queue is local. No remote worker, cross-machine scheduling, or high-availability claim is made.
- These tests do not establish support for arbitrary x86-64 or ARM64 hardware. First-boot identity, updates, rollback, recovery and image reproducibility still require separate validation.
