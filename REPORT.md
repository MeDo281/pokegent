# SINGLE_TILE_NAV — committed water-surf training reach never surfaces

Branch: `hotfix/engine_single_tile_reach` (worktree)
Base: `c537219` (= current LIVE head, `live-c5372191`)
Date: 2026-12-05

Incidents:
- `/home/hermes/pokejev-private/incidents/20261205T010000.000000Z-SINGLE_TILE_NAV`
- `/home/hermes/pokejev-private/incidents/20261205T000340.124428Z-RUN_CHURN`

## Symptom
A Surf-capable player on open water (One Island, map 3:12) with a standing `train`
objective is offered **only single-tile surf/walk moves** (`tile:15:18`, `tile:14:16`,
each 1–2 steps) and never a multi-step committed `reach:` target. The agent hops
`14:18 / 15:18 / 15:19` forever — the run analysis recorded `tile:14:18` repeated 8× and
the child oscillated without a committed far target. Every wild-training objective becomes
a treadmill (~1 encounter per several minutes) and trips `RUN_CHURN` / `TILE_SPAM`.

## Root cause
Two cooperating gaps.

1. **No water-training target exists.** `enumerate_targets()` only produces committed-run
   targets for tall grass (`grass_targets`) and cave floor (`cave_training_targets`), both
   gated on *land* encounter tiles. A surfing player is on `encounter == "water"`, so on a
   surf-only stretch neither fires. The only surfaced movement is `movement_tiles` — for a
   surfer that returns the far ends of the straight swim lines inside the current patch,
   which (on the tiny 5-tile pond `(14,16)` the player is stuck in) collapse to adjacent
   1–2 step `tile:` hops. Nothing commits the player into a bounded run that just keeps
   rolling encounter steps until a battle.

2. **A standing `train` objective never marks any training option `serves_goal`.**
   `serves_goal()` returned `kind == "grass"` only when `here == goal_map`; a standing
   `train` objective carries no target map, so `goal_map` is `None`, every option returned
   `False`, and the decider had no reason to prefer a run over the cheapest micro-move.

## Fix (smallest root-cause; no legality loosened)

### `pokegent/actions/field/targets.py` — new `water_training_targets()`
For a **surfing** player, collect every reachable swimmer water tile (surfable, reachable,
`is_swimmer`), pick the farthest reachable pair as the run pole, and emit one committed
target:

```
reach:<x>:<y>, kind="grass", endpoints=(far_pair), info.surface="water"
"Surf-train on this open water (commit to the run)"
```

It is registered in `enumerate_targets()` under the existing `training=True` flag, right
beside `cave_training_targets`. Because it is `kind="grass"`, it reuses the **existing**
`WALK_IN_GRASS` executor → `_run_grass` macro: the agent commits, and the generator swims
back-and-forth between the two poles (rolling one water-encounter step each) until a battle
or the 120-step bound — the committed multi-step analogue of tall-grass grinding. No new
executor, no legality change; the plan to reach the first pole is still proven by ordinary
`plan_target` before the option is `LEGAL`.

### `pokegent/navigation/serving.py` — train run serves a standing goal
The `train` branch of `serves_goal()` now marks a grass-kind run (tall-grass, cave floor,
**or open-water surf**) as serving when on the current map and the goal is either
same-map or names no map (`goal_map is None or here == goal_map`). A `train` objective
that names a *different* map still refuses foreign-map runs.

## RED → GREEN proof

### RED (before the fix)
```
tests/incidents/test_engine_single_tile_reach.py::test_expected_legal_option F
E  AssertionError: No committed water-training reach surfaced; player=(14,18) surfing=True.
   Enum nav ids: ['dismount:13:16','edge:E:3:45','sign:0','sign:1','talk:2','tile:14:16',
                  'tile:15:18','warp:3:12:0',...]
1 failed in 26.29s
```

### GREEN (after the fix)
```
tests/incidents/test_engine_single_tile_reach.py::test_expected_legal_option .
1 passed in 53.70s
```

Emitted option (probed):
```
reach:14:16   steps=2  serves_goal=True  | Surf-train on this open water (commit to the run)
```
The 1–2 step `tile:` micro-moves are now joined by a committed `reach:` that serves the
objective, so the decider no longer has to micro-manage.

## Regression run
```
$ .venv/bin/python -m pytest tests/incidents/test_engine_single_tile_reach.py \
    $(ls tests/*.py | grep -iE "field|surf|navigation|training|grass|cave|target|serving") -q
388 passed, 1 skipped in 29.16s
```

## Ruff
```
$ .venv/bin/ruff check pokegent/actions/field/targets.py pokegent/navigation/serving.py \
    tests/incidents/test_engine_single_tile_reach.py
All checks passed!
```

## Fixture note
The incident `options.json` was captured without a `scene_id`; the offline loader needs one,
so the fixture (`tests/incidents/engine_single_tile_reach/options.json`) was normalized with
`scene_id: field.free` (verified against the checkpoint: `field.free`, not busy).

## Scope / open items
- NOT done (per task limits): not pushed, not merged, no service restarted, no release dir
  touched, no legality checks loosened.
- The committed run reuses the proven `WALK_IN_GRASS`/`_run_grass` path; a live
  before/after on the One Island water pond is recommended before upstream merge so the
  encounter rate can be confirmed end-to-end.
