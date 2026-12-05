#!/usr/bin/env bash
# Build the Linux release of hushcap: dist/hushcap/ and dist/hushcap_<version>_amd64.deb (+ .sha256).
#
#   packaging/linux/build-deb.sh               build with this machine's python3
#   packaging/linux/build-in-container.sh      build inside Ubuntu 22.04 (what releases use)
#
# The .deb runs on the Ubuntu release it was built on and newer ones (glibc is backward compatible
# only), so release builds come from the container. Needs: python3 (3.9+) with venv and tkinter,
# binutils, dpkg-deb, fakeroot. Uses a dedicated virtual environment under build/ with only the
# runtime dependencies and the pinned PyInstaller.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT"
PYTHON=${PYTHON:-python3}
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' src/hushcap/__init__.py)
ARCH=$(dpkg --print-architecture)
OS=$(. /etc/os-release && echo "$ID$VERSION_ID")  # subshell: os-release also defines VERSION
VENV="build/venv-linux-$OS"
PY="$VENV/bin/python"
BUNDLE=dist/hushcap
DEB="dist/hushcap_${VERSION}_${ARCH}.deb"

step() { printf '\033[36m==> %s\033[0m\n' "$*"; }

step "Create build environment ($VENV)"
[ -x "$PY" ] || "$PYTHON" -m venv "$VENV"
"$PY" -m pip install --quiet --upgrade pip
"$PY" -m pip install --quiet ".[build]"

step "Bundle with PyInstaller"
"$PY" -m PyInstaller --noconfirm --clean --distpath dist --workpath build/pyinstaller-linux \
    packaging/linux/hushcap.spec

step "Relink vendored libraries to the system"
# Wheels vendor some LGPL/GPL libraries under hashed names (sherpa-onnx: ALSA's libasound; numpy
# built for Python < 3.11: libgfortran, libquadmath). The spec leaves them out; point whatever
# needs them at the system library instead: libfoo-<hash>.so.N -> libfoo.so.N
for f in $(find "$BUNDLE" -type f -name '*.so*'); do
    for lib in $(readelf -d "$f" | sed -n 's/.*(NEEDED).*\[\(lib\(asound\|gfortran\|quadmath\)-[^]]*\)\]/\1/p'); do
        sys_lib=$(echo "$lib" | sed 's/^\(lib[a-z]*\)-[0-9a-f-]*\.so\.\([0-9]*\).*/\1.so.\2/')
        echo "    $(basename "$f"): $lib -> $sys_lib"
        "$VENV/bin/patchelf" --replace-needed "$lib" "$sys_lib" "$f"
    done
done

step "Collect third-party licenses"
"$PY" packaging/collect_licenses.py "$BUNDLE"

step "Smoke test"
out=$("$BUNDLE/hushcap" --version)
[ "$out" = "hushcap $VERSION" ] || { echo "unexpected --version output: $out" >&2; exit 1; }
echo "    $out"

[ -f "$BUNDLE/_internal/soundcard/pulseaudio.py.h" ] || { echo "soundcard's pulseaudio.py.h is missing" >&2; exit 1; }

step "Check bundled libraries"
# Only libraries whose licenses were checked and are covered by collect_licenses.py may be bundled
# (see .claude/skills/license-check); anything else stops the build until someone decides.
ALLOWED='^(libpython3|libtcl8|libtk8|libBLT|libmpdec|libscipy_openblas|libonnxruntime|libsherpa-onnx|_sherpa_onnx|_cffi_backend|_tkinter)'
unknown=$(find "$BUNDLE" -name '*.so*' ! -path '*/lib-dynload/*' ! -path '*/_internal/numpy/*' -printf '%f\n' \
          | sort -u | grep -v -E "$ALLOWED" || true)
if [ -n "$unknown" ]; then
    echo "libraries without a license decision in the bundle:" >&2
    echo "$unknown" | sed 's/^/    /' >&2
    exit 1
fi

# Depends: the package of every library the bundle links to but does not contain. 64-bit time_t
# packages (libasound2t64, ...) provide their old names, so those keep the .deb installable on
# Ubuntu 22.04 and newer whichever release built it. libpulse is loaded at run time by soundcard.
system_packages() {
    local lib path pkg
    for lib in $(find "$BUNDLE" -type f \( -name '*.so*' -o -name hushcap \) -exec readelf -d {} + 2>/dev/null \
                 | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p' | sort -u); do
        [ -n "$(find "$BUNDLE" -name "$lib" -print -quit)" ] && continue
        path=$(ldconfig -p | awk -v l="$lib" '$1 == l && /x86-64/ {print $NF; exit}')
        [ -n "$path" ] || { echo "missing system library: $lib" >&2; exit 1; }
        pkg=$(dpkg -S "$path" 2>/dev/null || dpkg -S "$(readlink -f "$path")" 2>/dev/null \
              || dpkg -S "/usr$path" 2>/dev/null) || { echo "no package owns $path" >&2; exit 1; }
        pkg=${pkg%%:*}
        echo "${pkg%t64}"
    done
    echo libpulse0
}
DEPS=$(system_packages | sort -u | grep -v '^libc6$')
echo "    links to: $(echo $DEPS)"

step "Assemble $DEB"
STAGE=build/deb-root
rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" "$STAGE/opt" "$STAGE/usr/bin" "$STAGE/usr/share/applications" \
    "$STAGE/usr/share/icons/hicolor/256x256/apps" "$STAGE/usr/share/doc/hushcap"
cp -a "$BUNDLE" "$STAGE/opt/hushcap"
ln -s /opt/hushcap/hushcap "$STAGE/usr/bin/hushcap"
"$PY" -c 'import sys; sys.path.insert(0, "src"); from hushcap.desktop import entry_text
print(entry_text(["hushcap"]), end="")' > "$STAGE/usr/share/applications/hushcap.desktop"
cp src/hushcap/assets/hushcap.png "$STAGE/usr/share/icons/hicolor/256x256/apps/hushcap.png"
{
    echo "hushcap is MIT licensed (below). It bundles third-party components; their notices and"
    echo "license texts are in /opt/hushcap/THIRD_PARTY_NOTICES.txt and /opt/hushcap/licenses/."
    echo
    cat LICENSE
} > "$STAGE/usr/share/doc/hushcap/copyright"
chmod -R u=rwX,go=rX "$STAGE"  # 755 dirs/executables, 644 files, whatever the umask

# the glibc minimum is the build system's
GLIBC=$(ldd --version | sed -n '1s/.* \([0-9]\+\.[0-9]\+\)$/\1/p')
DEPENDS="libc6 (>= $GLIBC)$(printf ', %s' $DEPS)"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: hushcap
Version: $VERSION
Architecture: $ARCH
Maintainer: Huy Luong Duc <huyluongme.cs@gmail.com>
Installed-Size: $(du -sk --apparent-size "$STAGE" | cut -f1)
Depends: $DEPENDS
Recommends: pipewire-pulse | pulseaudio
Section: sound
Priority: optional
Homepage: https://github.com/huyluongme/hushcap
Description: private, offline live captions for desktop audio
 hushcap shows live captions for what your computer plays (system audio)
 or for a microphone. Speech recognition runs locally (NVIDIA Parakeet-TDT
 110M via sherpa-onnx); no audio or text leaves the computer.
 .
 The speech models (about 110 MB) are downloaded once, after asking, into
 the user's data folder (~/.local/share/hushcap).
EOF

mkdir -p dist
rm -f "$DEB" "$DEB.sha256"
fakeroot dpkg-deb --build -Zxz "$STAGE" "$DEB" >/dev/null
(cd dist && sha256sum "$(basename "$DEB")" > "$(basename "$DEB").sha256")
echo "    $DEB ($(du -m "$DEB" | cut -f1) MB)"
echo "    sha256 $(cut -d' ' -f1 "$DEB.sha256")"
