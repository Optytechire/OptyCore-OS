#!/bin/sh
# Build a Debian Stable live/installer image with the tested OptyCore package.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
WORK="$ROOT/build/live-image-trixie-boot-desktop"
PACKAGE="$ROOT/dist/optycore-os_0.0.7_all.deb"
OUTPUT="$ROOT/dist/optycore-os-0.0.7-amd64.iso"

[ "$(id -u)" -eq 0 ] || { echo "Run image/build.sh as root inside a Linux build VM." >&2; exit 2; }
[ -f "$PACKAGE" ] || { echo "Build the tested Debian package first." >&2; exit 2; }
(
  cd "$ROOT/dist"
  sha256sum -c optycore-os_0.0.7_all.deb.sha256 >/dev/null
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
# A failed hook can leave live-build stage markers while the chroot has been
# rolled back to bootstrap. Reset derived stages before every retry; keep the
# downloaded package cache and the separate validated release artifacts.
if [ -d config ]; then
  lb clean --all
fi
lb config --mode debian --distribution trixie --architectures amd64 \
  --binary-image iso-hybrid --bootloaders "grub-pc grub-efi" --debian-installer live \
  --debian-installer-gui false --archive-areas "main non-free-firmware" --apt-recommends false \
  --bootappend-live "boot=live components quiet splash" \
  --linux-flavours amd64 --iso-volume OPTYCORE_BD1 \
  --iso-application "OptyCore OS boot and desktop candidate" \
  --iso-publisher "Optytech"
mkdir -p config/package-lists config/packages.chroot config/includes.chroot/usr/share/optycore \
  config/includes.chroot/etc/skel/.config/openbox config/includes.chroot/etc/firefox/policies \
  config/includes.chroot/etc/apt/sources.list.d config/includes.installer \
  config/includes.chroot/usr/lib/optycore/voice config/includes.chroot/usr/share/optycore/models \
  config/includes.chroot/usr/share/doc/optycore-os config/includes.chroot/usr/lib/optycore/inference/vulkan \
  config/includes.chroot/usr/share/applications config/includes.chroot/usr/share/optycore/branding \
  config/includes.chroot/usr/share/plymouth/themes/optycore \
  config/includes.chroot/etc/skel/.config/pcmanfm/optycore \
  config/includes.chroot/etc/skel/.config/lxpanel/optycore/panels \
  config/includes.chroot/etc/skel/Desktop config/includes.chroot/etc/lightdm \
  config/includes.chroot/etc/default/grub.d config/bootloaders/grub-pc config/hooks/live
mkdir -p config/bootloaders/grub-pc/live-theme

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
if [ ! -f "$VENDOR/llama-b13132-bin-ubuntu-vulkan-x64.tar.gz" ]; then
  curl -fL --retry 3 -o "$VENDOR/llama-b13132-bin-ubuntu-vulkan-x64.tar.gz" \
    'https://github.com/ggml-org/llama.cpp/releases/download/b13132/llama-b13132-bin-ubuntu-vulkan-x64.tar.gz'
fi
echo '96e875d4870a1d0607132b4447a19ef01ea1551f51c25515e97ff4fbf6ad5b2f  '"$VENDOR/llama-b13132-bin-ubuntu-vulkan-x64.tar.gz" | sha256sum -c -
if [ ! -f "$VENDOR/qwen2.5-0.5b-instruct-q4_k_m.gguf" ]; then
  curl -fL --retry 3 -o "$VENDOR/qwen2.5-0.5b-instruct-q4_k_m.gguf" \
    'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf'
fi
echo '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db  '"$VENDOR/qwen2.5-0.5b-instruct-q4_k_m.gguf" | sha256sum -c -
mkdir -p "$VENDOR/llama-cpu" "$VENDOR/llama-vulkan"
tar -xzf "$VENDOR/llama-b13132-bin-ubuntu-x64.tar.gz" -C "$VENDOR/llama-cpu"
tar -xzf "$VENDOR/llama-b13132-bin-ubuntu-vulkan-x64.tar.gz" -C "$VENDOR/llama-vulkan"
cp -a "$VENDOR/llama-cpu/llama-b13132/llama-server" \
  "$VENDOR/llama-cpu/llama-b13132/llama-bench" \
  "$VENDOR/llama-cpu/llama-b13132/"lib*.so* config/includes.chroot/usr/lib/optycore/inference/
cp -a "$VENDOR/llama-vulkan/llama-b13132/llama-server" \
  "$VENDOR/llama-vulkan/llama-b13132/llama-bench" \
  "$VENDOR/llama-vulkan/llama-b13132/"lib*.so* config/includes.chroot/usr/lib/optycore/inference/vulkan/
cp "$VENDOR/qwen2.5-0.5b-instruct-q4_k_m.gguf" config/includes.chroot/usr/share/optycore/models/
cp "$VENDOR/llama-cpu/llama-b13132/LICENSE" config/includes.chroot/usr/share/doc/optycore-os/llama-cpp-LICENSE
cp "$ROOT/LICENSE" config/includes.chroot/usr/share/doc/optycore-os/qwen-model-LICENSE
cp "$ROOT/image/packages.list" config/package-lists/optycore.list.chroot
cp "$PACKAGE" config/packages.chroot/
cp "$ROOT/LICENSE" config/includes.chroot/usr/share/optycore/LICENSE
cp "$ROOT/README.md" config/includes.chroot/usr/share/optycore/README.md
cp "$ROOT/image/welcome.html" config/includes.chroot/usr/share/optycore/welcome.html
cp "$ROOT/image/openbox-autostart" config/includes.chroot/etc/skel/.config/openbox/autostart
cp "$ROOT/image/optycore-workspace.desktop" config/includes.chroot/usr/share/applications/
cp "$ROOT/image/optycore-workspace.desktop" config/includes.chroot/etc/skel/Desktop/
cp "$ROOT/image/by-optytech.desktop" config/includes.chroot/etc/skel/Desktop/By-Optytech.desktop
cp "$ROOT/image/desktop-files.desktop" config/includes.chroot/etc/skel/Desktop/Files.desktop
cp "$ROOT/image/desktop-browser.desktop" config/includes.chroot/etc/skel/Desktop/Web-Browser.desktop
cp "$ROOT/image/desktop-terminal.desktop" config/includes.chroot/etc/skel/Desktop/Terminal.desktop
chmod 755 config/includes.chroot/etc/skel/Desktop/*.desktop
cp "$ROOT/image/lxpanel-panel" config/includes.chroot/etc/skel/.config/lxpanel/optycore/panels/panel
cp "$ROOT/image/pcmanfm-desktop.conf" config/includes.chroot/etc/skel/.config/pcmanfm/optycore/desktop-items-0.conf
cp "$ROOT/image/lightdm-gtk-greeter.conf" config/includes.chroot/etc/lightdm/lightdm-gtk-greeter.conf
cp "$ROOT/image/grub-installed.cfg" config/includes.chroot/etc/default/grub.d/50-optycore.cfg
cp "$ROOT/image/grub-config.cfg" config/bootloaders/grub-pc/config.cfg
cp "$ROOT/image/grub-theme.txt" config/bootloaders/grub-pc/live-theme/theme.txt
cp "$ROOT/image/branding/grub-splash.png" config/bootloaders/grub-pc/splash.png
cp "$ROOT/image/optycore.plymouth" "$ROOT/image/optycore.script" \
  config/includes.chroot/usr/share/plymouth/themes/optycore/
cp "$ROOT/image/branding/boot-logo.png" config/includes.chroot/usr/share/plymouth/themes/optycore/
cp "$ROOT/image/branding/wallpaper.png" "$ROOT/image/branding/icon.png" \
  config/includes.chroot/usr/share/optycore/branding/
cp "$ROOT/image/plymouth.hook.chroot" config/hooks/live/010-optycore-plymouth.hook.chroot
chmod 755 config/hooks/live/010-optycore-plymouth.hook.chroot
cp "$ROOT/image/firefox-policies.json" config/includes.chroot/etc/firefox/policies/policies.json
cp "$ROOT/image/debian.sources" config/includes.chroot/etc/apt/sources.list.d/optycore.sources
cp "$ROOT/image/preseed.cfg" config/includes.installer/preseed.cfg
lb build

ISO=$(find . -maxdepth 1 -type f -name '*.iso' -print -quit)
[ -n "$ISO" ] || { echo "live-build did not produce an ISO." >&2; exit 1; }
cp "$ISO" "$OUTPUT"
SIZE=$(stat -c %s "$OUTPUT")
[ "$SIZE" -lt 2147483648 ] || { echo "ISO exceeds GitHub's 2 GiB release-asset limit." >&2; exit 1; }
(
  cd "$ROOT/dist"
  sha256sum "$(basename "$OUTPUT")" > "$(basename "$OUTPUT").sha256"
)
du -h "$OUTPUT"
