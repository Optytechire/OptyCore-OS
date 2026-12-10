#!/bin/sh
# Build a Debian Stable live/installer image with the tested OptyCore package.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
WORK="$ROOT/build/live-image-trixie-apt"
PACKAGE="$ROOT/dist/optycore-os_0.0.4_all.deb"

[ "$(id -u)" -eq 0 ] || { echo "Run image/build.sh as root inside a Linux build VM." >&2; exit 2; }
[ -f "$PACKAGE" ] || { echo "Build the tested Debian package first." >&2; exit 2; }
(
  cd "$ROOT/dist"
  sha256sum -c optycore-os_0.0.4_all.deb.sha256 >/dev/null
) || { echo "The OptyCore package checksum failed." >&2; exit 2; }
command -v lb >/dev/null || { echo "live-build is required." >&2; exit 2; }
command -v xorriso >/dev/null || { echo "xorriso is required." >&2; exit 2; }
command -v curl >/dev/null || { echo "curl is required for pinned offline voice components." >&2; exit 2; }
[ -f /usr/share/keyrings/debian-archive-keyring.gpg ] || {
  echo "Debian archive keyring is required; refusing an unverified bootstrap." >&2
  exit 2
}

mkdir -p "$WORK"
cd "$WORK"
lb config --mode debian --distribution trixie --architectures amd64 \
  --binary-image iso-hybrid --bootloaders "grub-pc grub-efi" --debian-installer live \
  --debian-installer-gui false --archive-areas main --apt-recommends false \
  --linux-flavours amd64 --iso-volume OPTYCORE_004 \
  --iso-application "OptyCore OS 0.0.4 development" \
  --iso-publisher "Optytech"
mkdir -p config/package-lists config/packages.chroot config/includes.chroot/usr/share/optycore \
  config/includes.chroot/etc/skel/.config/openbox config/includes.chroot/etc/firefox/policies \
  config/includes.chroot/etc/apt/sources.list.d config/includes.installer \
  config/includes.chroot/usr/lib/optycore/voice config/includes.chroot/usr/share/optycore/models \
  config/includes.chroot/usr/share/doc/optycore-os config/includes.chroot/usr/lib/optycore/inference \
  config/includes.chroot/usr/share/applications

# Pin and verify the offline multilingual speech runner and weights before including them.
VENDOR="$ROOT/build/vendor"
mkdir -p "$VENDOR"
if [ ! -f "$VENDOR/whisper-bin-ubuntu-x64.tar.gz" ]; then
  curl -fL --retry 3 -o "$VENDOR/whisper-bin-ubuntu-x64.tar.gz" \
    'https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-ubuntu-x64.tar.gz'
fi
echo 'a6199027fe5b4239c84171d2bca4c0ff44ec86a515494d5a39b237b212d429bd  '"$VENDOR/whisper-bin-ubuntu-x64.tar.gz" | sha256sum -c -
if [ ! -f "$VENDOR/ggml-tiny.bin" ]; then
  curl -fL --retry 3 -o "$VENDOR/ggml-tiny.bin" \
    'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.bin'
fi
echo 'be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21  '"$VENDOR/ggml-tiny.bin" | sha256sum -c -
tar -xzf "$VENDOR/whisper-bin-ubuntu-x64.tar.gz" -C "$VENDOR"
cp -a "$VENDOR/whisper-bin-ubuntu-x64/whisper-cli" \
  "$VENDOR/whisper-bin-ubuntu-x64/"lib*.so* config/includes.chroot/usr/lib/optycore/voice/
cp "$VENDOR/ggml-tiny.bin" config/includes.chroot/usr/share/optycore/models/
cp "$VENDOR/whisper-bin-ubuntu-x64/LICENSE" config/includes.chroot/usr/share/doc/optycore-os/whisper-cpp-LICENSE

# The small default language model makes the built-in agent usable offline.
if [ ! -f "$VENDOR/llama-b13132-bin-ubuntu-x64.tar.gz" ]; then
  curl -fL --retry 3 -o "$VENDOR/llama-b13132-bin-ubuntu-x64.tar.gz" \
    'https://github.com/ggml-org/llama.cpp/releases/download/b13132/llama-b13132-bin-ubuntu-x64.tar.gz'
fi
echo '881768c96a88784bfd9e90e68855612ab3929a03c2e58c80b5492fa396588529  '"$VENDOR/llama-b13132-bin-ubuntu-x64.tar.gz" | sha256sum -c -
if [ ! -f "$VENDOR/qwen2.5-0.5b-instruct-q4_k_m.gguf" ]; then
  curl -fL --retry 3 -o "$VENDOR/qwen2.5-0.5b-instruct-q4_k_m.gguf" \
    'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf'
fi
echo '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db  '"$VENDOR/qwen2.5-0.5b-instruct-q4_k_m.gguf" | sha256sum -c -
tar -xzf "$VENDOR/llama-b13132-bin-ubuntu-x64.tar.gz" -C "$VENDOR"
cp -a "$VENDOR/llama-b13132/llama-server" \
  "$VENDOR/llama-b13132/"lib*.so* config/includes.chroot/usr/lib/optycore/inference/
cp "$VENDOR/qwen2.5-0.5b-instruct-q4_k_m.gguf" config/includes.chroot/usr/share/optycore/models/
cp "$VENDOR/llama-b13132/LICENSE" config/includes.chroot/usr/share/doc/optycore-os/llama-cpp-LICENSE
cp "$ROOT/LICENSE" config/includes.chroot/usr/share/doc/optycore-os/qwen-model-LICENSE
cp "$ROOT/image/packages.list" config/package-lists/optycore.list.chroot
cp "$PACKAGE" config/packages.chroot/
cp "$ROOT/LICENSE" config/includes.chroot/usr/share/optycore/LICENSE
cp "$ROOT/README.md" config/includes.chroot/usr/share/optycore/README.md
cp "$ROOT/image/welcome.html" config/includes.chroot/usr/share/optycore/welcome.html
cp "$ROOT/image/openbox-autostart" config/includes.chroot/etc/skel/.config/openbox/autostart
cp "$ROOT/image/optycore-workspace.desktop" config/includes.chroot/usr/share/applications/
cp "$ROOT/image/firefox-policies.json" config/includes.chroot/etc/firefox/policies/policies.json
cp "$ROOT/image/debian.sources" config/includes.chroot/etc/apt/sources.list.d/optycore.sources
cp "$ROOT/image/preseed.cfg" config/includes.installer/preseed.cfg
lb build

ISO=$(find . -maxdepth 1 -type f -name '*.iso' -print -quit)
[ -n "$ISO" ] || { echo "live-build did not produce an ISO." >&2; exit 1; }
cp "$ISO" "$ROOT/dist/optycore-os-0.0.4-live-amd64.iso"
SIZE=$(stat -c %s "$ROOT/dist/optycore-os-0.0.4-live-amd64.iso")
[ "$SIZE" -lt 2147483648 ] || { echo "ISO exceeds GitHub's 2 GiB release-asset limit." >&2; exit 1; }
(
  cd "$ROOT/dist"
  sha256sum optycore-os-0.0.4-live-amd64.iso > optycore-os-0.0.4-live-amd64.iso.sha256
)
du -h "$ROOT/dist/optycore-os-0.0.4-live-amd64.iso"
