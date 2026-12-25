# What is always true at runtime

What we are building and what counts as a fix is in [the working agreement](docs/working-agreement.md).

**Everywhere**

- Facts come from the game's memory and from the user's ROM. An observation that cannot be read is said to
  be missing, never guessed.
- One emulator has one writer.
- Every action is checked against current memory before the input and verified against it afterwards. An
  action whose legality is unknown is not executed as a typed action.
- Optional providers may fail; the game goes on without them.
- ROMs, saves and generated game data stay outside this checkout ([local data](docs/local-data.md)).

**Open mode** (`field.open: true`, set by `pokegent play`) is how Pokegent is meant to be played:

- The agent has what a person with the console has: every choice of the screen, and the buttons on every
  settled screen.
- An unknown screen does not end the run. The agent gets the picture and the buttons.
- YES to something that cannot be undone is a typed option marked `irreversible`. Choosing it is the
  decision. A blind A is held back while such a question may be open.

**Without open mode** (`pokegent run` with its defaults) the runtime is stricter:

- Unknown legality and unknown screens pause the run, except for the small set of safe actions in hybrid
  mode ([contracts](docs/contracts.md), rule 8).
- It never releases a Pokémon, throws away HMs or key items, stores the last healthy Pokémon or confirms a
  question that cannot be undone, unless the current objective says so.
