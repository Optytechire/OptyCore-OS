# Debian live image — 0.0.4 development release

## Base and scope

OptyCore uses Debian 13 Stable (trixie) on amd64. Debian provides the maintained kernel, security archive, APT, live-build and a live installer in one packaging family. Ubuntu 24.04 LTS remains the release-test VM for the standalone package and local-model workflow. Keeping the Python service in a `.deb` also lets it run on an existing Debian or Ubuntu installation without replacing the host OS.

The image includes Xorg/Openbox/Tint2, PCManFM, LXTerminal, NetworkManager, Firefox ESR, FFmpeg, Debian's installer launcher and the OptyCore package. At login it starts a local workspace, task worker and CPU-only llama.cpp server. The image includes Qwen2.5 0.5B Q4_K_M weights, whisper.cpp and a multilingual tiny speech model. It has no GPU backend or headless Server edition. The image configures Debian's signed Stable, updates and security repositories for use after installation; run `sudo apt update` once while online before searching for new packages. Firefox enterprise policy disables telemetry, studies, remote improvements and its automatic updater; Debian package updates remain the administrator's responsibility.

## Build

Use a disposable amd64 Linux build VM with `live-build`, `xorriso`, `squashfs-tools`, `debootstrap`, `curl` and the Debian archive keyring. Run the package release gate first:

```bash
python3 scripts/check_release.py
sudo sh image/build.sh
cd dist
sha256sum -c optycore-os-0.0.4-live-amd64.iso.sha256
```

The script checks the local `.deb` sidecar, verifies SHA-256 for pinned upstream model and runner downloads, configures Debian Stable sources, builds a hybrid ISO and rejects images at or above 2 GiB. Debian archive signatures must verify. The image is *not* byte-for-byte reproducible while the Debian mirrors move; pinning an archive snapshot remains a future gate. A `.pyz`, source ZIP and `.deb` are byte-for-byte reproducible under the current release gate.

## VM use

Create an isolated amd64 VM with at least 4 GiB RAM and a 16 GiB virtual disk. Attach the ISO as a virtual optical drive, choose **Live system (amd64)**, and allow automatic live login. The local workspace should open without a remote account. Run `optycore hardware` in a terminal to check the packaged CLI. To install, detach any auxiliary test disc, choose **Start installer** from the boot menu and follow Debian's guided partitioning **only on the VM's disposable disk**. The exact 0.0.4 ISO booted live, installed to the disposable VM disk and rebooted into the workspace. Its live and installed systems passed the offline agent-action and workflow check. The installed system refreshed the signed Debian repositories and completed an application search, install preview and explicitly confirmed installation of `sl`. Physical hardware and UEFI boot remain separate gates.

The 0.0.2 ISO passed live and installed-disk boot after `user-setup` was added explicitly under `--apt-recommends false`. The first 0.0.3 candidate booted and installed but left only a disabled CD-ROM APT source, so it was not released. The corrected image carries signed `.sources` entries and an installer preseed that disables CD-ROM entries; the installed VM passed `apt update` and application installation. See [Desktop operation](DESKTOP.md), [VM testing](VM_TESTING.md) and [benchmarks](BENCHMARKS.md).
