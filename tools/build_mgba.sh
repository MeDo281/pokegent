#!/usr/bin/env bash
# Build the pinned mGBA release with its Python binding, for hosts without a ready-made pair:
# macOS (Apple silicon and Intel) and Linux other than Ubuntu 24.04 x86_64. Called by install.sh.
#
#   bash tools/build_mgba.sh <new-directory> <python3.11 of the target environment>
#
# Needs a C compiler, make and patch. Everything else is downloaded with a fixed hash into
# <new-directory>. Installs the binding into the given environment and changes nothing else.
set -euo pipefail

[ $# -eq 2 ] || { echo "usage: $0 <new-directory> <python>" >&2; exit 2; }
root=$1
python=$2
tools="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
version=0.10.5
archive_url="https://github.com/mgba-emu/mgba/archive/$version.tar.gz"
archive_sha=91d6fbd32abcbdf030d58d3f562de25ebbc9d56040d513ff8e5c19bee9dacf14

fail() { echo "ERROR: $*" >&2; exit 1; }
case "$root" in /*) ;; *) fail "the directory must be an absolute path" ;; esac
[ ! -e "$root" ] || fail "$root exists; choose a new directory"
if [ "$(uname -s)" = Darwin ]; then
  # /usr/bin/cc exists without the tools and only opens a dialog, so ask for the tools themselves.
  xcode-select -p >/dev/null 2>&1 || fail "needs Apple's command line tools: xcode-select --install"
fi
for command in cc make patch curl tar; do
  command -v "$command" >/dev/null ||
    fail "needs $command; docs/getting-started/platforms.md has the package list for your system"
done
sha256() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi; }

mkdir -p "$root/lib"
log="$root/build.log"
trap 'echo "ERROR: the mGBA build failed; last lines of $log:" >&2; tail -n 25 "$log" >&2' ERR

curl --fail --silent --show-error --location --max-time 300 --output "$root/mgba.tar.gz" "$archive_url"
[ "$(sha256 "$root/mgba.tar.gz" | cut -d' ' -f1)" = "$archive_sha" ] || fail "mGBA archive hash mismatch"
tar -xzf "$root/mgba.tar.gz" -C "$root"
source="$root/mgba-$version"
patch -d "$source" -p1 <"$tools/mgba-$version.patch" >"$log"

# The build tools get their own environment; the player's environment only receives the wheel.
"$python" -m venv "$root/tools" >>"$log" 2>&1
"$root/tools/bin/python" -m pip install --quiet --disable-pip-version-check --require-hashes \
  -r "$tools/mgba-build.lock" >>"$log" 2>&1

# CMake must see exactly this interpreter, not another Python on the host. mGBA itself calls no
# Python, so the linker drops the library again: a second libpython in the process would crash.
include="$("$python" -c 'import sysconfig; print(sysconfig.get_path("include"))')"
library="$("$python" - <<'PY'
import sys, sysconfig
from pathlib import Path
get = sysconfig.get_config_var
names = [n for n in (get("LDLIBRARY"), get("INSTSONAME"), get("LIBRARY")) if n]
places = [p for p in (get("LIBDIR"), get("PYTHONFRAMEWORKPREFIX"), get("LIBPL"),
                      f"{sys.base_prefix}/lib", get("LIBDIR") and get("MULTIARCH")
                      and f"{get('LIBDIR')}/{get('MULTIARCH')}") if p]
print(next((str(Path(p, n)) for n in names for p in places if Path(p, n).is_file()), ""))
PY
)"
[ -f "$include/Python.h" ] && [ -n "$library" ] ||
  fail "this Python has no development files; use a uv-managed Python 3.11"
if [ "$(uname -s)" = Darwin ]; then
  set -- "-DCMAKE_OSX_ARCHITECTURES=$(uname -m)" "-DCMAKE_SHARED_LINKER_FLAGS=-Wl,-dead_strip_dylibs"
else
  set -- "-DCMAKE_SHARED_LINKER_FLAGS=-Wl,--as-needed"
fi

export PATH="$root/tools/bin:$PATH" GIT_CEILING_DIRECTORIES="$root"
# The generated CFFI code passes a va_list as void*, which GCC 14 turned from a warning into an error.
export CFLAGS="${CFLAGS:-} -Wno-error=incompatible-pointer-types"
cmake -S "$source" -B "$root/build" "$@" -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_PYTHON=ON -DBUILD_SHARED=ON -DBUILD_STATIC=OFF -DBUILD_QT=OFF -DBUILD_SDL=OFF \
  -DBUILD_GL=OFF -DBUILD_GLES2=OFF -DBUILD_GLES3=OFF -DUSE_EPOXY=OFF -DUSE_FFMPEG=OFF \
  -DUSE_LUA=OFF -DUSE_SQLITE3=OFF -DUSE_LIBZIP=OFF -DUSE_MINIZIP=OFF -DUSE_ELF=OFF \
  -DUSE_EDITLINE=OFF -DUSE_GDB_STUB=OFF -DUSE_DISCORD_RPC=OFF -DUSE_PNG=OFF \
  -DPYTHON_EXECUTABLE="$root/tools/bin/python" -DPYTHON_INCLUDE_DIR="$include" \
  -DPYTHON_LIBRARY="$library" >>"$log" 2>&1
jobs="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)"
make -C "$root/build" -j"$jobs" mgba >>"$log" 2>&1
make -C "$root/build" mgba-py-bdist >>"$log" 2>&1

# The binding looks for the library in the build directory (its run path), so that stays.
"$python" -m pip install --quiet --disable-pip-version-check --force-reinstall \
  "$source"/src/platform/python/dist/mgba-"$version"-*.whl >>"$log" 2>&1
trap - ERR
rm -rf "$root/tools" "$root/mgba.tar.gz" "$source"
touch "$root/ready"
