# WARP_PINGPONG — door-in/out warp offered as an equal "advance" move

Branch: `hotfix/warp-pingpong` (from `origin/main`)
Date: 2026-12-05

## Symptom
Recurring 12/02–12/04 on One Island: with an ACTIVE standing/same-map train objective
(e.g. `train_mt_ember_exterior`), the field planner kept offering the door warp back OUT
and the return warp back IN as competing choices — e.g. 4 of the last 12 choices were
`['warp:32:0:0', 'warp:3:12:0']` (in-and-out, no objective progress). Because the objective's
success probe needs a level/map-progress gain, stepping through the door churned instead of
committing to the run.

## Root cause (code bug — real, not agent-policy)
In `pokegent/navigation/serving.py::serves_goal` the `train` branch handled a **nameless
standing** train objective incorrectly. `_goal_map` returns `None` for a standing goal that
names no map (only a level/species probe). The train branch was:

```python
if kind == "grass" and (goal_map is None or here == goal_map):
    return True
if dest is not None:
    if dest == goal_map:
        return True
    if graph is not None and here is not None:
        return graph.leads_toward(here, dest, goal_map)   # goal_map is None here
return False
```

For a door / warp / edge target (`dest` set) under a nameless standing train objective,
`leads_toward(here, dest, None)` resolves the distance-to-goal for a `None` target, which
yields **`None`** — neither serve nor refuse. The builder treats a `None` serve as "no
`serves_goal` fact", so ranking offered that door transit as a plain state-changing 2-tier
move, co-equal with the serving on-map run. The decider picked the door in/out instead of
committing to the serving run, and ping-ponged.

The authoritative doctrine was already correct — a standing/same-map train objective is
served **only by the committed on-map training run**; a **different-map** door transit must
**refuse** — but the implementation leaked it: the same-map case refused (because
`leads_toward` against a real goal map returns False for the deader door), while the nameless
case returned `None`. The fix closes that asymmetry.

## Fix (ponytail)
`pokegent/navigation/serving.py` — guard `leads_toward` behind `goal_map is not None`:

```python
if goal_map is not None and graph is not None and here is not None:
    return graph.leads_toward(here, dest, goal_map)
return False
```

A door-in/out transit on a nameless standing grind now REFUSES (`False`) instead of being
left unjudged. The grass branch (same-map or nameless = serves the run, from PR#542/#543)
is untouched, so the water-training reach and the different-map "reach" path (a door that
genuinely leads toward a named foreign target still serves `True`) are preserved. No legality
check is loosened.

## RED → GREEN proof
New offline test `tests/test_train_standing_warp_refusal.py` (no ROM, synthetic 2-map grid:
building `(3,25)` ↔ town `(3,7)`).

**RED (before the fix)** — 3 failures:
```
test_nameless_standing_train_refuses_door_warps[door OUT to the town]         FAILED (None is False)
test_nameless_standing_train_refuses_door_warps[return warp back IN...]      FAILED (None is False)
test_foreign_map_train_door_out_toward_goal_still_serves                     FAILED (False is True)
```
(The foreign-map case failed only due to a wrong warp direction in my first fixture draft; it
was corrected to the true toward-goal door and guards the reach path, not the bug.)

**GREEN (after the fix)** — all 5 pass:
```
tests/test_train_standing_warp_refusal.py ........                        5 passed in 0.52s
```
The added `is False` on door OUT / return IN is the churn reproducer.

## Regression sweep
```
$ .venv/bin/python -m pytest tests/ -k "nav or serving or target or field or water or train" -q
731 passed, 2 skipped, 4359 deselected in 21.86s

$ .venv/bin/python -m pytest tests/test_serving.py tests/test_train_serving_hardening.py \
    tests/test_water_training_targets.py tests/test_navigation_serving.py \
    tests/test_train_standing_warp_refusal.py -q
30 passed in 0.69s
```
(The second list is the key PR#542/#543 reach + serving + my new file.)

## Ruff
```
$ .venv/bin/ruff check pokegent/navigation/serving.py tests/test_train_standing_warp_refusal.py
All checks passed!
$ .venv/bin/ruff format --check pokegent/navigation/serving.py tests/test_train_standing_warp_refusal.py
2 files already formatted
```

## Files changed
- `pokegent/navigation/serving.py` — one-line guard + explanatory comment.
- `tests/test_train_standing_warp_refusal.py` — new offline regression test (5 cases).

## Notes / constraints respected
- Did **not** touch the authoritative serving rule (same-map/nameless = serves the run,
  different-map = refuse).
- Did **not** regress water-training reach (PR#542/#543 tests pass).
- ROM-gated `tests/incidents/` not run (no `FIRERED_ROM_PATH`); relied on synthetic offline
  tests per the task.
- No push / merge / deploy / restart.
