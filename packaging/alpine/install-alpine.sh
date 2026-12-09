#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
    echo "Run this installer as root inside Alpine Linux." >&2
    exit 1
fi

archive=${1:-}
if [ -z "$archive" ] || [ ! -f "$archive" ]; then
    echo "Usage: sh install-alpine.sh /path/to/optycore-os-micro.pyz" >&2
    exit 2
fi

command -v python3 >/dev/null
command -v rc-service >/dev/null
python3 "$archive" --version >/dev/null

if ! id -u optycore >/dev/null 2>&1; then
    addgroup -S optycore
    adduser -S -D -H -G optycore -h /var/lib/optycore optycore
fi

script_dir=$(CDPATH= cd "$(dirname "$0")" && pwd)
mkdir -p /opt/optycore /var/lib/optycore
cp "$archive" /opt/optycore/optycore.pyz
chmod 0644 /opt/optycore/optycore.pyz
chown root:root /opt/optycore/optycore.pyz
chown optycore:optycore /var/lib/optycore
chmod 0700 /var/lib/optycore
cp "$script_dir/optycore-worker" /etc/init.d/optycore-worker
chmod 0755 /etc/init.d/optycore-worker
rc-update add optycore-worker default
if rc-service optycore-worker status >/dev/null 2>&1; then
    rc-service optycore-worker restart
else
    rc-service optycore-worker start
fi
echo "optycore worker installed and running."
