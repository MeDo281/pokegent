# macOS native mGBA notes (community, unsupported)

These are field notes from one private installation, not a support claim. The documented and
tested boundary stays the [Ubuntu 24.04 amd64 setup](native-install.md). Nothing here changes
Pokegent code, contracts or defaults.

## Observed boundary

| Host | Architecture | Python | mGBA binding | Evidence |
|---|---|---|---|---|
| macOS 27.2 (Apple silicon) | arm64 | CPython 3.11.18 (uv) | 0.10.5, built from source | Several days of `pokegent` supervisor segments with RAM-verified System One moves, restart from published saves |
| macOS 13.2.1 (Intel Core i5) | x86_64 | CPython 3.11 (uv) | 0.10.5, built from source | The same save resumed after a move between machines; RAM-verified moves, stream `/ws/frames` at 60 frames/s |

Neither host ran the full public check suite for this note. The ROM was the user's own
FireRed (USA) 1.0, verified by SHA-1 against the ROM profiles, and the local data were
created with `pokegent rom-data setup` as documented.

## Why a source build

The PyPI `mgba==0.10.2` macOS wheels are x86_64 only, and no package ships the native library
the binding loads. The notarized mGBA app is a GUI, not the Python binding. Both hosts built
the official mGBA 0.10.5 release source, pinned by hash, with its Python binding.

## Build outline

Use a project-only CPython 3.11 environment and CMake 3.x (3.31 worked; the project is a legacy
CMake layout). Build only the library and the Python binding:

```sh
PY=/path/to/venv/bin/python
INC=$("$PY" -c 'import sysconfig; print(sysconfig.get_paths()["include"])')
LIB=$(ls "$("$PY" -c 'import sysconfig; print(sysconfig.get_config_var("LIBDIR"))')"/libpython3.11*.dylib | head -1)
cmake ../mgba-0.10.5 -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES="$(uname -m)" \
  -DBUILD_PYTHON=ON -DBUILD_SHARED=ON -DBUILD_STATIC=OFF -DBUILD_QT=OFF -DBUILD_SDL=OFF \
  -DBUILD_GL=OFF -DBUILD_GLES2=OFF -DBUILD_GLES3=OFF -DUSE_EPOXY=OFF -DUSE_FFMPEG=OFF \
  -DUSE_LUA=OFF -DUSE_SQLITE3=OFF -DUSE_LIBZIP=OFF -DUSE_MINIZIP=OFF -DUSE_ELF=OFF \
  -DUSE_GDB_STUB=OFF -DUSE_DISCORD_RPC=OFF -DUSE_PNG=OFF \
  -DPYTHON_EXECUTABLE="$PY" -DPYTHON_INCLUDE_DIR="$INC" -DPYTHON_LIBRARY="$LIB"
make -j2 mgba-py-bdist
```

Then install the produced wheel (`src/platform/python/dist/mgba-0.10.5-*.whl`) with `--no-deps`
into the same environment, and run the process with `DYLD_LIBRARY_PATH` set to the build
directory only.

Pitfalls seen on both hosts:

- **Wrong Python linked.** Without `PYTHON_INCLUDE_DIR` and `PYTHON_LIBRARY` from the exact
  environment's `sysconfig`, CMake can link another Python (for example Homebrew's) while it runs
  the intended interpreter. The import then fails or crashes.
- **Invalid wheel version from a release archive.** A release archive has no Git metadata
  (`GIT_REV=-1`), and the binding's `setup.py` then produces `0.10.5.-1+g(unknown)`, which
  setuptools rejects. A private one-line guard that skips the Git suffix when `GIT_REV` is `-1`
  fixed it. This is a local packaging workaround, not an mGBA or Pokegent change.
- **Missing e-reader symbol at import.** With FFmpeg off, the CFFI header parse still declares the
  FFmpeg-backed e-reader scanner, and import fails on `EReaderAnchorListAppend`. Guarding those
  declarations in `include/mgba/gba/interface.h` and `include/mgba/internal/gba/cart/ereader.h`
  with `#if defined(USE_FFMPEG) || !defined(PYCPARSE)` fixed it. Do not stub the functions.
- **Bundled libpng and newer SDKs.** On the Apple-silicon host the bundled libpng failed on the
  removed `fp.h`; pointing CMake at an SDK-compatible libpng worked, and `-DUSE_PNG=OFF` avoided
  it on the Intel host. Pokegent's stream did not need mGBA's PNG support in this setup.
- **Loader diagnosis.** For import errors, compare `otool -L` and `nm -gu` of the binding with
  `nm -gU` of the dylib instead of widening `DYLD_LIBRARY_PATH`.

## Not covered

No claim for other macOS versions, for Rosetta, for 24/7 operation or for any release gate. The
loopback-only rules for the stream, dashboard and agent ports apply unchanged.
