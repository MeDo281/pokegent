# Setup check: `pokegent doctor`

```sh
~/.pokegent/bin/pokegent doctor --rom /path/to/firered.gba
```

It reads and reports, and changes nothing: no game, no network, no model. It exits with 0 if nothing is in
the way (`static_preflight_passed`) and with 2 if something is (`blocked`).

The JSON (`setup-doctor/1`) has one entry per check with a status and a reason:

| Check | `pass` means | If it is `blocked` |
|---|---|---|
| `host` | Linux or macOS on x86_64 or arm64 | On Windows, use WSL ([platforms](platforms.md#windows)) |
| `python` | CPython 3.11 | Run `bash tools/install.sh` |
| `mgba_metadata` | The emulator package has a version the installer uses | Run `bash tools/install.sh` |
| `rom` | The file is FireRed USA Rev 0, checked by its hash | Use the right ROM; the name of the file does not matter |

`native_abi`, `local_data`, `runtime` and `gameplay` always say `pending`: only a start can prove them.
`pokegent play` does that. The next step after a pass is [playing](../play.md).

The report contains no path and no ROM hash.
