# Debian live image — 0.0.2 development build

## Base and scope

The first bootable OptyCore image uses Debian 13 Stable (trixie) on amd64. Debian provides the maintained kernel, security archive, APT, live-build and a live installer in one packaging family. Ubuntu 24.04 LTS remains the release-test VM for the standalone OptyCore package and local-model workflow. Keeping the Python service in a `.deb` also lets it run on an existing Debian or Ubuntu installation without replacing the host OS.

The image includes a minimal Xorg/Openbox/Tint2 desktop, PCManFM, LXTerminal, NetworkManager, Firefox ESR, an offline OptyCore welcome page, Debian's installer launcher, and the OptyCore 0.0.2 package. It does not include model weights, llama.cpp binaries, a GPU backend, or a headless Server edition. The browser's enterprise policy disables telemetry, studies, remote improvements and its automatic updater; Debian package updates remain the administrator's responsibility.

## Build

Use a disposable amd64 Linux build VM with `live-build`, `xorriso`, `squashfs-tools`, `debootstrap`, and the Debian archive keyring. Run the package release gate first:

```bash
python3 scripts/check_release.py
sudo sh image/build.sh
cd dist
sha256sum -c optycore-os-0.0.2-live-amd64.iso.sha256
```

The script checks the local `.deb` sidecar, configures Debian Stable sources, includes the tested package, builds a hybrid ISO and rejects images at or above 2 GiB. Debian archive signatures must verify. The image is *not* byte-for-byte reproducible while the Debian mirrors move; pinning an archive snapshot and checking a second-build hash is a future gate. A `.pyz`, source ZIP and `.deb` are byte-for-byte reproducible under the current release gate.

## VM use

Create an isolated amd64 VM with at least 4 GiB RAM and a 16 GiB virtual disk. Attach the ISO as a virtual optical drive, choose **Live system (amd64)**, and allow the live user to log in automatically. The welcome page opens from the image, without a remote asset. Run `optycore hardware` in a terminal to check the packaged CLI. To install, choose **Start installer** from the boot menu and follow Debian's guided partitioning **only on the VM's disposable disk**. The installer and installed-disk boot are tested on this disposable VM disk before publication. Physical hardware and UEFI boot remain separate gates.

The first build failed its live-login test because `user-setup` was omitted under `--apt-recommends false`. The package was added explicitly, the ISO rebuilt, and the corrected image reached the welcome desktop in VirtualBox. The final image also sets a no-telemetry Firefox policy. That exact ISO booted, completed a CPU benchmark, installed to the VM disk, and rebooted to the desktop with OptyCore 0.0.2 present. The complete [package manifest](../image/debian13-amd64-packages.txt), test record and limits are in [VM testing](VM_TESTING.md); CPU inference results are in [benchmarks](BENCHMARKS.md).
