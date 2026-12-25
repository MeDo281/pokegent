#!/usr/bin/env bash
# One-command install for Linux, WSL and macOS: Python environment, native mGBA and a `pokegent`
# launcher, all inside one private directory. Needs no root. Safe to run again: finished steps are
# kept. It downloads pinned, hash-checked artifacts and never touches a ROM or a save.
# What each system needs first: docs/getting-started/platforms.md
#
#   bash tools/install.sh            # installs to ~/.pokegent (or $POKEGENT_HOME)
#   ~/.pokegent/bin/pokegent play --rom /path/to/firered.gba
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
home="${POKEGENT_HOME:-$HOME/.pokegent}"
wheel=mgba-0.10.2-cp311-cp311-manylinux1_x86_64.whl
wheel_url="https://files.pythonhosted.org/packages/ef/35/e36389901864add5e02c23c548358a54c852e15a5b116d25157d1449c1c5/$wheel"
wheel_sha=bdfd9157e09041ebcbcde59a8bc3c82de6e70394552449b8f03e4e392adcadbd

fail() { echo "ERROR: $*" >&2; exit 1; }
platforms=docs/getting-started/platforms.md
# Ubuntu 24.04 x86_64 has a ready-made library and binding; elsewhere the same emulator is built.
mgba_version=0.10.5
case "$(uname -s)" in
  Darwin) ;;
  Linux)
    if [ "$(uname -m)" = x86_64 ] && (. /etc/os-release && [ "$ID-$VERSION_ID" = ubuntu-24.04 ]); then
      mgba_version=0.10.2
    fi ;;
  *) fail "on Windows, run this inside WSL; see $platforms" ;;
esac

mkdir -p "$home"
chmod 700 "$home"
home="$(cd "$home" && pwd)"
case "$home/" in "$repo"/*) fail "POKEGENT_HOME must be outside the checkout" ;; esac
PATH="$PATH:$HOME/.local/bin"
python="$home/venv/bin/python"

if [ ! -x "$python" ]; then
  echo "== Python 3.11 environment"
  if command -v uv >/dev/null; then
    uv venv --quiet --python 3.11 --seed "$home/venv"
  elif command -v python3.11 >/dev/null; then
    python3.11 -m venv "$home/venv"
  else
    fail "needs uv (https://docs.astral.sh/uv/) or python3.11; see $platforms"
  fi
fi

has_binding() {
  "$python" -c 'import sys
from importlib.metadata import version
assert version("mgba") == sys.argv[1]' "$mgba_version" 2>/dev/null
}
new_native() { # keep an interrupted earlier attempt, but out of the way
  if [ -e "$home/native" ]; then mv "$home/native" "$home/native.incomplete-$(date +%s)"; fi
}

if [ "$mgba_version" = 0.10.5 ]; then
  if [ ! -e "$home/native/ready" ] || ! has_binding; then
    echo "== mGBA $mgba_version, built from source (a few minutes)"
    new_native
    bash "$repo/tools/build_mgba.sh" "$home/native" "$python"
  fi
else
  if [ ! -e "$home/native/lib/libinih.so.1" ]; then # the last file the helper creates
    echo "== native mGBA library"
    new_native
    bash "$repo/tools/setup_mgba_env.sh" "$home/native" >/dev/null ||
      fail "if a host library is missing: sudo apt-get install -y libmgba0.10t64, then run this again"
  fi
  if ! has_binding; then
    echo "== mGBA Python binding"
    mkdir -p "$home/downloads"
    curl --fail --silent --show-error --location --max-time 120 \
      --output "$home/downloads/$wheel" "$wheel_url"
    echo "$wheel_sha  $home/downloads/$wheel" | sha256sum --check --quiet
    "$python" -m pip install --quiet --disable-pip-version-check "$home/downloads/$wheel"
  fi
fi

echo "== Pokegent from $repo"
"$python" -m pip install --quiet --disable-pip-version-check -e "$repo" \
  >"$home/install.log" 2>&1 || { cat "$home/install.log" >&2; fail "pip install failed"; }

mkdir -p "$home/bin"
cat > "$home/bin/pokegent" <<LAUNCHER
#!/usr/bin/env bash
# Written by tools/install.sh. The library path stays private to this command.
export POKEGENT_HOME="\${POKEGENT_HOME:-$home}"
export LD_LIBRARY_PATH="$home/native/lib\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
exec "$home/venv/bin/pokegent" "\$@"
LAUNCHER
chmod 755 "$home/bin/pokegent"

LD_LIBRARY_PATH="$home/native/lib" "$python" -c 'import mgba.core' ||
  fail "mGBA does not load; see $platforms"
echo "Ready: $home/bin/pokegent play --rom /path/to/your/firered.gba"
