#!/bin/sh
# Use the release private key only on the publisher machine.
set -eu

if [ "$#" -ne 3 ]; then
    echo "Usage: sh scripts/build_apt_repo.sh DEB OUTPUT_DIRECTORY GPG_HOME" >&2
    exit 2
fi
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
deb=$(realpath "$1")
output=$(realpath -m "$2")
gpg_home=$(realpath "$3")
fingerprint=$(cat "$root/packaging/debian/optycore-archive.fingerprint")
version=$(dpkg-deb -f "$deb" Version)
[ "$(dpkg-deb -f "$deb" Package)" = optycore-os ]
[ "$(dpkg-deb -f "$deb" Architecture)" = all ]
case "$version" in
    *[!0-9.]*|.*|*.) echo "Expected a numeric OptyCore release version." >&2; exit 2 ;;
esac
mkdir "$output"
cd "$output"
mkdir -p pool
cp "$deb" "pool/optycore-os_$version"_all.deb
apt-ftparchive packages pool > Packages
gzip -n -k Packages
apt-ftparchive \
    -o APT::FTPArchive::Release::Origin=Optytech \
    -o 'APT::FTPArchive::Release::Label=OptyCore OS' \
    -o 'APT::FTPArchive::Release::Architectures=amd64 all' \
    -o 'APT::FTPArchive::Release::Description=OptyCore OS reviewed releases' \
    release . > Release.pending
mv Release.pending Release
gpg --homedir "$gpg_home" --batch --no-tty --local-user "$fingerprint" \
    --armor --digest-algo SHA512 --clearsign --output InRelease Release
