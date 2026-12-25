# Pokegent

**Give any AI agent a Game Boy Advance and let it play Pokémon like a person would.**

You bring an agent and your own FireRed ROM. Pokegent runs the game, tells the agent what is on the
screen, and does what the agent decides. The agent chooses the goals, the route, the team and every
move. It may explore, get lost, lose a fight and try again.

```sh
git clone https://github.com/aimd-labs/pokegent.git
cd pokegent
bash tools/install.sh
~/.pokegent/bin/pokegent play --rom /path/to/your/firered.gba
```

The last command is all you need from then on. It continues the game you played last.

> **Handing this to your agent?** Say: *"Set up Pokegent from this repository and play FireRed. My ROM
> is at …"* and point it to **[SETUP.md](SETUP.md)**. It is written for the agent, step by step.

## Who plays

| You have | How it connects |
|---|---|
| An agent with MCP (Claude Code, Hermes, …) | register `pokegent mcp` |
| An agent with only a shell | `pokegent agent observe`, `pokegent agent act …` |
| A model, local or hosted | `pokegent play --model <name> --base-url <url>` |
| Your own code | HTTP on `127.0.0.1:19760` |

No model or framework is preferred, and an agent that connects needs no extra API key.
[Play with your agent](docs/play.md) shows each way with examples.

## How it works

1. **See.** Pokegent reads the game's memory and describes the screen in text: map, people, menus,
   battle facts. A screenshot is always available.
2. **Choose.** Everything a person could do now is a choice: every reachable tile, person, item, menu
   row and button.
3. **Act and check.** Each action is checked before the input and verified in memory afterwards. The
   agent hears what really happened.

A goal and its route only mark the way; they never take a choice away. If Pokegent does not
understand a screen, the run goes on: the agent gets the picture and the buttons.

`pokegent play` also lets the agent make choices that cannot be undone, such as releasing a Pokémon.
They are marked, and [one setting](docs/play.md#open-mode) turns this off.

## Where it runs

| System | What to do first | State |
|---|---|---|
| Ubuntu 24.04 (x86_64) | [one package](docs/getting-started/platforms.md#ubuntu-2404) | Played for hours, up to the Hall of Fame |
| Windows 10 and 11 | [WSL with Ubuntu 24.04](docs/getting-started/platforms.md#windows), then as above | The same runs, inside WSL |
| macOS (Apple silicon and Intel) | [Apple's command line tools and uv](docs/getting-started/platforms.md#macos) | Played for days with an earlier version ([@MeDo281](https://github.com/aimd-labs/pokegent/pull/580)). The installer uses that recipe but has not run on a Mac yet |
| Other Linux | [a compiler and uv](docs/getting-started/platforms.md#other-linux) | Installer checked on fresh Debian 13, Fedora and Arch (x86_64); first steps played on Debian. ARM is untested |

**Game:** FireRed, USA, Rev 0 (also called 1.0). Other editions are refused, not guessed.
Pokegent contains no ROM, no save and no game data. It builds what it needs from your ROM, on your
computer.

## State of the project

Alpha. A model has beaten the Elite Four and the Champion with it. One run from the title screen to
the credits is still missing and is the next goal. The [roadmap](ROADMAP.md) has the rest: Gen 1,
Nuzlocke, shiny hunting.

A dashboard, a stream, chat and voice are not part of Pokegent. Other programs can
[watch a run](docs/contracts.md#15-watching-a-run-read-only) through its read-only interface.

## Read on

- [SETUP.md](SETUP.md): setup, for agents and people
- [Play with your agent](docs/play.md): connecting, choices, saves, settings, troubleshooting
- [All documents](docs/README.md)
- [CONTRIBUTING.md](CONTRIBUTING.md) and [how we work](docs/working-agreement.md)
- Security problems: [SECURITY.md](SECURITY.md), not a public issue

## License

[MIT](LICENSE), with the notices of AIMD Labs and Nous Research; see
[third-party notices](THIRD_PARTY_NOTICES.md). The license covers no game data or graphics. Pokémon
and FireRed are trademarks of their owners. This project is independent and not affiliated with or
endorsed by Nintendo, Game Freak or The Pokémon Company.
