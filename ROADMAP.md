# Roadmap

**The goal:** any agent, with any model, plays Pokémon like a person with the console in hand: one
command to start, every choice open, no artificial limits.

The order was agreed with Falk on 25 December 2026. There are no dates. An item is done when it has
happened in the real game.

## Now

| Step | Done when | Issues |
|---|---|---|
| **1. FireRed from the title screen to the credits** | One agent does it in one game on `main`, without help from outside. | [#135](https://github.com/aimd-labs/pokegent/issues/135), [#138](https://github.com/aimd-labs/pokegent/issues/138) |
| The live game runs on `main` | The live commit is on `main`, and `next` is archived. | [#917](https://github.com/aimd-labs/pokegent/issues/917), [#919](https://github.com/aimd-labs/pokegent/issues/919) |
| One command on every system | A game was played after `tools/install.sh` on Linux, WSL and macOS. | [#555](https://github.com/aimd-labs/pokegent/issues/555) |

What stops a run comes first, then what a person can do and the agent cannot, then speed, then comfort.

## Next

| Step | What it is | Start from |
|---|---|---|
| **2. Gen 1 (Red and Blue)** | The same way of playing with a second game and the PyBoy emulator. | [#567](https://github.com/aimd-labs/pokegent/issues/567), [Nous pokemon-agent](https://github.com/NousResearch/pokemon-agent), [audit](docs/research/agent-frameworks/nous-upstream.md) |
| **3. Add-ons, first Nuzlocke** | A small interface for own rules, and Nuzlocke as the first user of it. The rules are the player's choice and never part of the core. | [proposal](docs/architecture/addon-extension-contract.md) |
| **4. Shiny hunting** | An add-on on the same interface. | [PokéBot Gen3](https://github.com/40Cakes/pokebot-gen3), [comparison](docs/research/game-mechanics/pokebot-gen3.md) |

## Later, not decided

Other Gen 3 games, Nintendo DS ([research](docs/research/emulator-backends/nds-automation.md)), speedruns,
comparing models from the same save. System One, the optional fast decision model, stays an add-on
([#134](https://github.com/aimd-labs/pokegent/issues/134)).

## Not here

Dashboard, stream, Discord, Twitch and voice. They are projects of their own and
[read a run](docs/contracts.md#15-watching-a-run-read-only) from outside.

## Open question for Falk

What may the agent know about a map it has not seen yet
([#690](https://github.com/aimd-labs/pokegent/issues/690))? Until this is decided, nothing changes there.

How we get there is in the [working agreement](docs/working-agreement.md).
