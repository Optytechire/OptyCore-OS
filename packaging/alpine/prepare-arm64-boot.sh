#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ] || [ "$(uname -m)" != "aarch64" ]; then
    echo "Run as root inside the installed Alpine ARM64 system." >&2
    exit 1
fi

if [ ! -f /etc/default/grub ]; then
    echo "No GRUB configuration was found." >&2
    exit 1
fi

# Alpine's setup-disk can put the Linux device name ttyAMA0 into GRUB's
# numeric --unit option. The UEFI console already carries serial output.
if grep -q -- '--unit=ttyAMA0' /etc/default/grub; then
    sed -i \
        -e 's/^GRUB_SERIAL_COMMAND=.*/GRUB_SERIAL_COMMAND=""/' \
        -e 's/^GRUB_TERMINAL_INPUT=.*/GRUB_TERMINAL_INPUT="console"/' \
        -e 's/^GRUB_TERMINAL_OUTPUT=.*/GRUB_TERMINAL_OUTPUT="console"/' \
        /etc/default/grub
    grub-mkconfig -o /boot/grub/grub.cfg
fi
