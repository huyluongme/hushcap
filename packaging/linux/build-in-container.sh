#!/usr/bin/env bash
# Build the release .deb inside Ubuntu 22.04, so it installs on Ubuntu 22.04 and every newer release
# (a binary built against a newer glibc does not run on an older one).
#
#   packaging/linux/build-in-container.sh            # Ubuntu 22.04 (default)
#   BASE=ubuntu:24.04 packaging/linux/build-in-container.sh
#
# Needs podman (sudo apt install podman) or docker. The repository is mounted at the same path inside
# the container; rootless podman writes the output as your user: dist/hushcap_<version>_amd64.deb.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
BASE=${BASE:-ubuntu:22.04}
ENGINE=${ENGINE:-$(command -v podman || command -v docker || true)}
[ -n "$ENGINE" ] || { echo "install podman (sudo apt install podman) or docker first" >&2; exit 1; }

# the libraries hushcap links to must be present so build-deb.sh can resolve its Depends
PACKAGES="python3 python3-venv python3-tk binutils fakeroot libasound2 libpulse0 libgfortran5 libquadmath0"

exec "$ENGINE" run --rm --network=host -v "$ROOT:$ROOT" -w "$ROOT" -e DEBIAN_FRONTEND=noninteractive \
    "docker.io/library/$BASE" bash -euc "
        apt-get update -qq
        apt-get install -y -qq --no-install-recommends $PACKAGES >/dev/null
        # PyInstaller needs the shared libpython of the distribution's python3 (e.g. libpython3.10)
        apt-get install -y -qq --no-install-recommends \$(python3 -c 'import sys; print(\"libpython%d.%d\" % sys.version_info[:2])') >/dev/null
        packaging/linux/build-deb.sh
    "
