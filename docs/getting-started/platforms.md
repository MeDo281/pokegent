# What each system needs first

`tools/install.sh` does the same on every system: a Python 3.11 environment, the mGBA emulator, Pokegent
and the launcher, all in `~/.pokegent`. It needs no root and changes nothing else. Only the steps on this
page come before it. How far each system is tested is in the [README](../../README.md#where-it-runs).

Everywhere you need [uv](https://docs.astral.sh/uv/getting-started/installation/), which brings the right
Python along:

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

An installed `python3.11` with its development files works too. Leave about 2 GB of disk space.

## Ubuntu 24.04

For x86_64. One package brings the libraries the emulator needs:

```sh
sudo apt-get update
sudo apt-get install -y git curl ca-certificates libmgba0.10t64
```

Then install uv and run `bash tools/install.sh`. This takes one to two minutes.

## Windows

The game runs inside WSL. mGBA has no Python binding for native Windows.

1. In PowerShell as administrator: `wsl --install -d Ubuntu-24.04`. Restart if Windows asks for it, open
   *Ubuntu 24.04* and create the user.
2. Inside Ubuntu, do the steps for [Ubuntu 24.04](#ubuntu-2404). Clone into the Linux home folder
   (`~/pokegent`), not under `/mnt/c`; it is much faster there.
3. The ROM can stay on the Windows side:
   `~/.pokegent/bin/pokegent play --rom "/mnt/c/Users/<you>/Games/firered.gba"`.

An agent on the Windows side reaches the game in one of two ways:

- MCP: `wsl` as the command with the arguments `-e /home/<you>/.pokegent/bin/pokegent mcp`
  ([example](../play.md#b-an-mcp-harness)).
- HTTP on `http://127.0.0.1:19760`, which WSL forwards by default.

## macOS

For Apple silicon and Intel. There is no ready-made emulator library, so the installer builds mGBA from its
official source. That needs Apple's command line tools, not the full Xcode and not Homebrew:

```sh
xcode-select --install     # opens a dialog; wait until it is finished
```

Then install uv and run `bash tools/install.sh`. The build runs once and takes a few minutes.

## Other Linux

For Debian, Fedora, Arch, other Ubuntu versions and ARM computers. The installer builds mGBA as on macOS and
needs a C compiler, make and patch:

| System | Packages |
|---|---|
| Debian, Ubuntu | `sudo apt-get install -y git curl ca-certificates build-essential patch` |
| Fedora | `sudo dnf install -y git curl gcc gcc-c++ make patch` |
| Arch | `sudo pacman -S --needed git curl base-devel` |

Then install uv and run `bash tools/install.sh`.

## When it does not work

| Message | What to do |
|---|---|
| `needs uv` | Install uv, open a new terminal and run the installer again. |
| `missing host library` | Install the packages from [Ubuntu 24.04](#ubuntu-2404). |
| `needs Apple's command line tools` | `xcode-select --install`, then run the installer again. |
| `the mGBA build failed` | Read `~/.pokegent/native/build.log`. Install the packages above and run the installer again; it starts the build afresh. |
| `this Python has no development files` | Install uv, remove `~/.pokegent/venv` and run the installer again. |
| `mGBA does not load` | On Ubuntu 24.04, install the package above. Otherwise report the message with system and architecture. |

`pokegent doctor --rom <path>` checks the system, Python, the emulator package and the ROM without
starting anything.

## What the installer uses

| System | mGBA | Source |
|---|---|---|
| Ubuntu 24.04 x86_64 | 0.10.2 | Ubuntu packages and the `mgba` wheel from PyPI (`tools/setup_mgba_env.sh`) |
| Everything else | 0.10.5 | The official source archive, with a small patch so that its Python binding builds (`tools/build_mgba.sh`, `tools/mgba-0.10.5.patch`) |

The emulator downloads and build tools have fixed hashes, and a mismatch stops the installation. The recipe
for the source build comes from the macOS notes by @MeDo281 (#580, #583).
