#!/bin/sh
# Apply the Server profile to a disposable, unpacked 0.0.8 live image.
set -eu

[ "$#" -eq 1 ] || { echo "Usage: sh image/server/stage.sh LIVE_ROOT" >&2; exit 2; }
source=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
root=$(realpath "$1")
[ "$root" != / ] && [ -f "$root/usr/share/optycore/README.md" ]
[ -d "$root/var/lib/dpkg" ] && [ -d "$root/etc/apt/sources.list.d" ]
[ "$(chroot "$root" /usr/bin/optycore --version)" = 0.0.8 ]
[ ! -e "$root/usr/sbin/policy-rc.d" ] || {
    echo 'The live root already has a service policy. Use a clean staging root.' >&2
    exit 2
}

printf '#!/bin/sh\nexit 101\n' > "$root/usr/sbin/policy-rc.d"
chmod 0755 "$root/usr/sbin/policy-rc.d"
trap 'rm -f -- "$root/usr/sbin/policy-rc.d"' EXIT
chroot "$root" /usr/bin/env DEBIAN_FRONTEND=noninteractive \
    /usr/bin/apt-get -y purge firefox-esr lightdm lightdm-gtk-greeter \
    lxpanel lxterminal openbox pcmanfm xserver-xorg xserver-xorg-core
rm -rf -- "$root/usr/lib/optycore/voice"
rm -f -- "$root/usr/share/optycore/models/ggml-tiny.bin"

install -D -m 0644 "$source/optycore-inference.service" \
    "$root/usr/lib/systemd/system/optycore-inference.service"
systemctl --root="$root" set-default multi-user.target
systemctl --root="$root" enable optycore-inference.service
printf 'OptyCore OS 0.0.8 Server \\n \\l\n\n' > "$root/etc/issue"
install -m 0644 "$source/../../docs/SERVER.md" "$root/usr/share/optycore/SERVER.md"
