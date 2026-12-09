# Virtual-machine validation for 0.0.1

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

Earlier Alpine Linux 3.25 development VMs booted from separate x86-64 VirtualBox and ARM64 QEMU disks. Their 19-test suites passed, and their unprivileged OpenRC workers restarted after reboot and processed queued fixture jobs. These are development VMs with local test credentials, not distributable images. The 0.0.1 source package uses the same runtime logic with a corrected version number and release tooling; the Ubuntu VM is the release validation target for this tag.

## Limits found

- VirtualBox could not obtain AMD-V directly while the Windows hypervisor was active, so it used its native execution fallback. The first two-vCPU Ubuntu boot showed a guest soft lockup. A one-vCPU configuration with KVM paravirtualization booted and passed the release gate. Disabling paravirtualization caused a guest IO-APIC timer panic. No Windows virtualization setting was changed.
- The VM has no GPU passthrough. Tests cover control-plane behavior and a synthetic loopback model response; they do not measure real model throughput, GPU scheduling, or quantization quality.
- The current SQLite queue is local. No remote worker, cross-machine scheduling, or high-availability claim is made.
- These tests do not establish support for arbitrary x86-64 or ARM64 hardware. Release images, first-boot identity, updates, rollback, and recovery still require separate validation.
