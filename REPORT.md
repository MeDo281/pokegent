# Issue #523 — mounted Fly/Dig-only player gets no dismount escape (frame-spin)

Branch: `hotfix/mounted_bikeoff_nogroundmove` (worktree)
Rebased: stale base `aa4f47c` → `origin/main` `89aefa5` (clean fast-forward; fix already merged as PR #524)
Date: 2026-12-04

## Symptom
A mounted (Bicycle) player on the map the objective targets frame-spins.  The only
movement-class options left were Fly/Dig.  `field.use_fly` / `field.use_dig_teleport` are
in `MOVEMENT_EXECUTORS`, so `bike.ensure_dismount_fallback`'s "can it still move?" check
(`moves_player`) counted them as a valid ground move.  The mounted check concluded the
player CAN move, so it surfaced **no `bike_off`** escape → frame-spin.  With `goal == here`
(and biking allowed), `bike.options` returns `[]`, so the fallback is the only edge that
could surface the escape.

## Root cause
The "can move" decision was split across two functions that disagreed about what counts:

- dead `builder.py::_bike_options` (`goal == here` branch) — never called.
- live `bike.options` (`goal != here` branch) — called from `builder.py:901`.
- live `bike.ensure_dismount_fallback` — called from `builder.py:938`, the only path that
  can add `bike_off` on the objective's own map.

The fallback used the broad `moves_player` (any `MOVEMENT_EXECUTOR` executor), which counts
off-map relocations (Fly/Dig) as if they moved the avatar on the current map.

## Fix (merged upstream as PR #524, commit `aa4f47c`)
A native `_has_ground_move()` that excludes non-ground off-map relocations, used by
`ensure_dismount_fallback`.  No legality loosened — Fly/Dig options are untouched; only the
dismount-suppression decision stops treating them as on-map movement.

```diff
+#: Off-map relocations that change map but are not a walk/warp/surf on the current map.
+_OFF_MAP_ONLY_EXECUTORS = frozenset({"field.use_fly", "field.use_dig_teleport"})
+
+def _has_ground_move(option: Option) -> bool:
+    return moves_player(option) and option.executor_ref not in _OFF_MAP_ONLY_EXECUTORS
+
-    if any(moves_player(option) for option in composed if option.id != "bike_off"):
+    if any(_has_ground_move(option) for option in composed if option.id != "bike_off"):
         return composed
```

Because the fix was already in `origin/main`, this branch adds a focused synthetic
regression test only — no source change needed here.

## WHAT THIS BRANCH ADDS
`tests/test_bike_mounted_current_map_523.py`:
1. `test_mounted_current_map_with_only_fly_offers_dismount_escape` — mounted on the
   objective's own map, only Fly/Dig + menu moves left: `bike_off` must be LEGAL with
   `executor_ref="field.toggle_bike"` / `postcondition_ref="field.bike_off"`.
2. `test_fly_and_dig_are_not_ground_moves` — Fly/Dig still count as `moves_player` but
   never as `_has_ground_move`; a walk offer does.

## RED (fix reverted to `moves_player`)
```
$ .venv/bin/python -m pytest tests/test_bike_mounted_current_map_523.py::test_mounted_current_map_with_only_fly_offers_dismount_escape -q
tests/test_bike_mounted_current_map_523.py::test_mounted_current_map_with_only_fly_offers_dismount_escape F
    assert "bike_off" in chooseable
E   AssertionError: assert 'bike_off' in {'dig:escaperope', 'fly:cerulean', 'item:13:none', 'open_start'}
1 failed in 0.63s
```

## GREEN (fix present)
```
$ .venv/bin/python -m pytest tests/test_bike_mounted_current_map_523.py tests/test_bike_mounted_deadlock.py -q
.........
9 passed in 0.62s
```

## Full suite (bike/field/nav/builder/probe/objective)
```
$ .venv/bin/python -m pytest tests/ -k "bike or field or nav or builder or probe or objective" -q
980 passed, 1 skipped, 4081 deselected in 76.08s (0:01:16)
```

## Ruff
```
$ .venv/bin/ruff check pokegent/actions/field/bike.py tests/test_bike_mounted_current_map_523.py tests/test_bike_mounted_deadlock.py
All checks passed!
```

(Note: the previous REPORT.md describing #501 Six Island Water Path was overwritten — this
worktree was reused; this file now documents #523 as tasked.)

## Scope / open items
- Rebased branch onto origin/main; confirms the #523 fix is already merged (PR #524).
- Regression test added and verified RED↔GREEN.
- NOT done (per task limits): not pushed, not merged, no units restarted, no release dir
  touched.
