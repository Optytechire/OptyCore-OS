#!/bin/sh
# Build a Debian Stable live/installer image with the tested OptyCore package.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
WORK="$ROOT/build/live-image-trixie"
PACKAGE="$ROOT/dist/optycore-os_0.0.2_all.deb"

[ "$(id -u)" -eq 0 ] || { echo "Run image/build.sh as root inside a Linux build VM." >&2; exit 2; }
[ -f "$PACKAGE" ] || { echo "Build the tested Debian package first." >&2; exit 2; }
(
  cd "$ROOT/dist"
  sha256sum -c optycore-os_0.0.2_all.deb.sha256 >/dev/null
) || { echo "The OptyCore package checksum failed." >&2; exit 2; }
command -v lb >/dev/null || { echo "live-build is required." >&2; exit 2; }
command -v xorriso >/dev/null || { echo "xorriso is required." >&2; exit 2; }
[ -f /usr/share/keyrings/debian-archive-keyring.gpg ] || {
  echo "Debian archive keyring is required; refusing an unverified bootstrap." >&2
  exit 2
}

mkdir -p "$WORK"
cd "$WORK"
lb config --mode debian --distribution trixie --architectures amd64 \
  --binary-image iso-hybrid --bootloaders "grub-pc grub-efi" --debian-installer live \
  --debian-installer-gui false --archive-areas main --apt-recommends false \
  --linux-flavours amd64 --iso-volume OPTYCORE_002 \
  --iso-application "OptyCore OS 0.0.2 development" \
  --iso-publisher "Optytech"
mkdir -p config/package-lists config/packages.chroot config/includes.chroot/usr/share/optycore \
  config/includes.chroot/etc/skel/.config/openbox config/includes.chroot/etc/firefox/policies
cp "$ROOT/image/packages.list" config/package-lists/optycore.list.chroot
cp "$PACKAGE" config/packages.chroot/
cp "$ROOT/LICENSE" config/includes.chroot/usr/share/optycore/LICENSE
cp "$ROOT/README.md" config/includes.chroot/usr/share/optycore/README.md
cp "$ROOT/image/welcome.html" config/includes.chroot/usr/share/optycore/welcome.html
cp "$ROOT/image/openbox-autostart" config/includes.chroot/etc/skel/.config/openbox/autostart
cp "$ROOT/image/firefox-policies.json" config/includes.chroot/etc/firefox/policies/policies.json
lb build

ISO=$(find . -maxdepth 1 -type f -name '*.iso' -print -quit)
[ -n "$ISO" ] || { echo "live-build did not produce an ISO." >&2; exit 1; }
cp "$ISO" "$ROOT/dist/optycore-os-0.0.2-live-amd64.iso"
SIZE=$(stat -c %s "$ROOT/dist/optycore-os-0.0.2-live-amd64.iso")
[ "$SIZE" -lt 2147483648 ] || { echo "ISO exceeds GitHub's 2 GiB release-asset limit." >&2; exit 1; }
(
  cd "$ROOT/dist"
  sha256sum optycore-os-0.0.2-live-amd64.iso > optycore-os-0.0.2-live-amd64.iso.sha256
)
du -h "$ROOT/dist/optycore-os-0.0.2-live-amd64.iso"
