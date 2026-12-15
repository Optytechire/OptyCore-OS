# System updates

On an installed OptyCore OS 0.0.8 system, open the applications menu and choose **System Updates**. Choose **Check for updates and preview changes**, then choose **Apply updates** when ready. The system asks for administrator authentication. Sign out and back in to reload OptyCore desktop processes, or restart when the system reports that a restart is required.

The same commands are available in a terminal:

    optycore update status
    sudo optycore update check
    sudo optycore update apply

Status shows APT's installed and cached candidate versions of OptyCore. Check refreshes package indexes and simulates the upgrade. Apply refreshes indexes again and hands control to APT for the interactive upgrade. A failed refresh aborts the upgrade. The command keeps packages that require removals on hold. The live session directs users to install OptyCore before applying updates.

## Update sources

The OptyCore archive carries the dpkg-managed OptyCore runtime and desktop update entry point. Its public signing key is installed under /usr/share/keyrings and scoped to the project's APT source. APT verifies signed metadata and package digests. The distro's configured Debian archives supply kernel, operating-system and security packages. Bundled model weights, voice assets, GPU runners and image-only branding are refreshed in installation media when changed.

Users on installed 0.0.7 can download the official 0.0.8 package and its SHA-256 file from the GitHub release. Compare the package with the published SHA-256 before the initial bootstrap. Install it with:

    sudo apt install ./optycore-os_0.0.8_all.deb

This preserves the existing home directory and per-user OptyCore state, and installs the public key for subsequent updates. The initial bootstrap package is distributed over GitHub HTTPS. The signed APT channel handles future package upgrades.

## Publishing the archive

Run the Linux release checks and VM installation and upgrade gates before publishing. The package publisher uses scripts/build_apt_repo.sh with the tested package, a new output directory and the protected GPG home. Publish InRelease and the indexes and versioned package together on the repository's apt branch. Keep older versioned package files available for clients holding earlier indexes. The signing private key stays in the publisher's restricted Linux environment. The public fingerprint is recorded in packaging/debian/optycore-archive.fingerprint.

Archive metadata uses GitHub HTTPS and a dedicated OpenPGP key. A cached signed archive can delay discovery of a new release. Normal APT upgrades preserve the installed version when an older archive is presented. Rotate the key by distributing a package that trusts both keys before signing exclusively with the replacement.

The updater has no scheduled installation or remote action endpoint. Major Debian release transitions and system rollback remain manual operations.
