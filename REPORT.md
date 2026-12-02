# Hotfix REPORT — dismount out-of-bounds canon (live-0452 Five Island Meadow)

Branch: `hotfix/fiveisland_dismount_navigation` (worktree)
Base: `hermes/live` @ `65d46cf`
Date: 2026-12-02

## Symptom
Player surfing at `(1,13)` on `Five Island, Meadow`; only dismount option to shore was
`dismount:-1:12`, but the executor rejected it with `E_BAD_ARGS` ("argument 'x' below 0" —
`coord = Arg(int, min=0, max=1023)` in `surf/macros.py`). The player was pinned on the
water; route planner exhausted its budget with no path to `FiveIsland_RocketWarehouse`.

## Root cause
`landing_groups()` (`pokegent/actions/field/surf/targets.py`) builds each shore piece
from all landing tiles the swimmer can step onto, including map-border / connection-ring
tiles with `x < 0` (the west edge of Five Island abuts the connection ring). It set the
group's canonical tile to `members[0]` — the smallest sorted tile, which can be an
out-of-bounds border tile. The option id and executor args are derived from that canon
(`dismount:<x>:<y>`), so an off-map canon produced an unexecutable option. The executor's
argument validator rejects it upstream of any input handling.

Landings for the blocked group: `[(-1,12), (0,12), (1,12)]` — in-bounds shore `(0,12)` /
`(1,12)` existed, but canon wrongly picked the border tile `(-1,12)`.

## Fix (smallest)
In `landing_groups()`, pick the canon as the smallest **in-bounds** member
(`0 <= x < width`, `0 <= y < height`) and skip the dismount group entirely when the whole
shore piece is off-map (no executable coordinate exists).

```diff
--- a/pokegent/actions/field/surf/targets.py
+++ b/pokegent/actions/field/surf/targets.py
@@ def landing_groups(...):
+def _in_bounds(state: MapState, tile: tuple[int, int]) -> bool:
+    """Whether a tile lies inside the walkable map rectangle (executable coordinates)."""
+    x, y = tile
+    return 0 <= x < state.layout.width and 0 <= y < state.layout.height
+
 def landing_groups(state: MapState, nav: N.Navigator, search: N.Search) -> list[LandingGroup]:
@@
         members = tuple(sorted(tile for tile in landings if tile in region))
         covered.update(members)
         found = tuple(e for e, _plan in reachable_exits(exits, flood_nav, flood))
-        groups.append(LandingGroup(members[0], members, len(region), found))
+        # A dismount option's coordinate is the smallest landing tile. Skip out-of-bounds
+        # border/connection ring landings (x<0 etc.) so the emitted option is executable;
+        # if the whole shore piece is off-map, no dismount is offered.
+        canon = next((t for t in members if _in_bounds(state, t)), None)
+        if canon is None:
+            continue
+        groups.append(LandingGroup(canon, members, len(region), found))
     return groups
```

Legally never relaxed: executor args still carry the same `dismount` verb and in-bounds
coords; the option id/canon is merely clamped to a valid shore tile.

## RED → green output

### RED (before fix) — `tests/test_field_surf_dismount_bounds.py`
New synthetic test models the live field: a shore at the north edge whose landings
extend to the west border tile `x=-1` (via a W connection), a single landing group mixing
in-bounds `(0..3,0)` and off-map `(-1,0)` landings.

```
$ .venv/bin/python -m pytest tests/test_field_surf_dismount_bounds.py -v
test_dismount_group_spanning_border_picks_in_bounds_canon FAILED
    AssertionError: out-of-bounds dismount canon x=-1: dismount:-1:0
test_dismount_option_never_references_out_of_bounds_coordinates FAILED
    AssertionError: dismount dismount:-1:0 targets x=-1 (out of bounds)
2 failed in 0.89s
```

### GREEN (after fix)
```
$ .venv/bin/python -m pytest tests/test_field_surf_dismount_bounds.py -v
test_dismount_group_spanning_border_picks_in_bounds_canon PASSED
test_dismount_option_never_references_out_of_bounds_coordinates PASSED
2 passed in 16.20s
```

### Verification of the border-only edge
With the whole shore off-map (land only at `x=-1`), `landing_groups()` now returns `[]`
— no broken dismount is offered at all (previously it emitted `dismount:-1:*`).

## Regression / lint
```
$ .venv/bin/python -m ruff check pokegent/actions/field/surf/targets.py tests/test_field_surf_dismount_bounds.py
All checks passed!

$ .venv/bin/python -m pytest tests/ -k "surf or dismount or field or swim or movement or landing" -q
492 passed, 1 skipped, 4470 deselected
```

## Files
- Modified: `pokegent/actions/field/surf/targets.py` (canon clamped to in-bounds; off-map shore skipped)
- Added: `tests/test_field_surf_dismount_bounds.py` (RED regression test)

## Scope
Not pushed, not merged, no units restarted, no release dir touched (per task limits).
