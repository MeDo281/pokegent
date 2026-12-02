# Hotfix REPORT — Six Island Water Path → RuinValley edge resolves to the wrong map (#501)

Branch: `hotfix/sevii_waterpath_ruinvalley_edge` (worktree)
Base: `hermes/live`
Date: 2026-12-02

## Symptom
On `SixIsland_WaterPath` (group 3, num 60) the engine surfaces `edge:W:3:61` for
RuinValley. Executing it runs and the map transitions, but lands the player on **base
Six Island** (RAM `SIXISLAND`) instead of RuinValley; `Marowak` takes walk damage and the
verifier fails `field.edge_done` (`E_POSTCONDITION_NOT_MET`, frame_limit). Live events:
`action.failed elapsed_frames=120 inputs=2 progressed=true`, map RAM never becomes
RuinValley.

## Root cause
`SixIsland_WaterPath` declares **three west connections** at different y-offsets:

| dest                   | group | num | offset |
|------------------------|-------|-----|--------|
| SixIsland_GreenPath    | 3     | 59  | 0      |
| SixIsland (base)       | 3     | 18  | 40     |
| SixIsland_RuinValley   | 3     | 61  | 80     |

`edge_targets()` keyed option ids by destination, so the three options did **not**
collapse. But `plan_target()` for an `edge` final matched `move.connection ==
target.edge` **by direction only**, ignoring which destination. Every west option
resolved to the *nearest* west ring tile — the Six Island seam at offset 40 — so any
west walk left WaterPath through the base Six Island edge and landed on base Six Island.

### Verified RuinValley identity (ROM tables, not a guess)
RuinValley = **group 3, number 61**.
- pret `data/maps/SixIsland_WaterPath/map.json` connections: `SixIsland_GreenPath`
  offset 0, `SixIsland` offset 40, `SixIsland_RuinValley` offset 80, all `left`.
- FireRed map-groups table: `Six Island Ruin Valley: 0x3D03` → group 0x03, num 0x3D = 61.
- `pret_map_groups.json` Group_003 index 61 is RuinValley; 60 WaterPath; 18 base Six
  Island; 59 GreenPath.
- The incident option id itself was already `edge:W:3:61`.

The "(group 37)" guess in the task brief is **incorrect**.

## Fix (smallest)
Pin each edge option to the exact seam it must cross, reusing the existing seam
machinery (`Target.at` + `travel_edge` seam args):
- `targets.py`: `_edge_seam(state, conn)` maps a connection's `offset` to the source-map
  tile the avatar must leave from (W→`(0,offset)`, E→`(width-1,offset)`,
  N→`(offset,0)`, S→`(offset,height-1)`). `edge_targets()` sets `Target.at = seam` and
  adds `offset`/`seam_x`/`seam_y` to `info`. `plan_target()` already filters
  `move.src != target.at`, so the plan now walks to the specific west ring tile (offset
  80) for the RuinValley option instead of the nearest west edge.
- `builder.py`: `TRAVEL_EDGE` executor args now carry `seam_x`/`seam_y`, so
  `travel_edge()` walks off the exact offset during execution.

Because `_find()` in `macros.py` re-derives the edge target (now seam-pinned) and
`travel_edge()` re-pins `at` from `seam_x`/`seam_y`, both the builder plan
(`plan_target`) and the runtime executor see the same explicit seam.

## Files changed
- `pokegent/actions/field/targets.py` — `_edge_seam()` added (L249); `edge_targets()`
  seam computation + `at=`/`offset`/`seam_x`/`seam_y` (L280-303).
- `pokegent/actions/field/builder.py` — `_executor()` edge case passes `seam_x`/`seam_y`
  (L2876-2892).
- `tests/test_field_edge_seam_disambiguation.py` — new synthetic RED/GREEN test.

## Tests

### RED (before fix)
```
$ .venv/bin/python -m pytest tests/test_field_edge_seam_disambiguation.py
test_field_edge_seam_disambiguation.py::test_ruin_valley_edge_target_pins_the_offset_80_seam FAILED
test_field_edge_seam_disambiguation.py::test_ruin_valley_plan_walks_off_the_offset_80_west_edge FAILED
test_field_edge_seam_disambiguation.py::test_green_path_plan_walks_off_the_offset_0_seam FAILED
3 failed, 2 passed in 0.62s
```
Exact assertion failures:
```
E  AssertionError: assert None == (0, 80)          # RuinValley target.at was never pinned
E       where None = Target(option_id='edge:W:3:61', ...).at
E  assert (0, 40) == (0, 80)                        # RuinValley plan steps off at offset 40
E  assert (0, 40) == (0, 0)                         # GreenPath option also planned to offset 40
```
The RED plan for **every** west option resolved to the Six Island seam `src == (0, 40)`
— exactly the live failure (walk west → base Six Island).

### GREEN (after fix)
```
$ .venv/bin/python -m pytest tests/test_field_edge_seam_disambiguation.py -q
5 passed in 0.75s
```
- `test_ruin_valley_edge_target_pins_the_offset_80_seam` — `at == (0, 80)`.
- `test_ruin_valley_plan_walks_off_the_offset_80_west_edge` — `plan.moves[-1].src == (0,80)`.
- `test_six_island_plan_walks_off_its_own_offset_40_seam` — `src == (0, 40)`.
- `test_green_path_plan_walks_off_the_offset_0_seam` — `src == (0, 0)`.
- `test_three_same_direction_edges_are_distinct_options` — option ids stay keyed by dest.

### Regression (related field / nav / plan / payload / route suites)
```
tests/test_field_map_only_arrival.py tests/test_field_surf_dismount_bounds.py \
tests/test_field_targets_hidden_flags.py tests/test_field_warp_trigger_seam.py \
tests/test_payload_route_edge_keys.py tests/test_hybrid_route_first.py
61 passed in 1.47s

tests/test_field_planned_prefix.py tests/test_field_scripted_door.py \
tests/test_field_fly_offering.py tests/test_no_objective_local_movement.py \
tests/test_planner_fossil_step.py tests/test_field_budget_diagnostic.py \
tests/test_field_guard_projection.py tests/test_objective_target_not_walkable.py
90 passed, 1 skipped in 1.34s
```
(The whole-suite `-k` run aborts collection on two optional-dependency modules needing
`uvicorn`/`starlette`; unrelated to this change.)

## Ruff
```
$ .venv/bin/ruff check pokegent/actions/field/targets.py pokegent/actions/field/builder.py \
    tests/test_field_edge_seam_disambiguation.py
All checks passed!
```

## Patch (verbatim `git diff`)
```
 pokegent/actions/field/builder.py | 12 +++++++++++-
 pokegent/actions/field/targets.py | 32 ++++++++++++++++++++++++++++++++
 2 files changed, 43 insertions(+), 1 deletion(-)
```
```diff
diff --git a/pokegent/actions/field/targets.py b/pokegent/actions/field/targets.py
--- a/pokegent/actions/field/targets.py
+++ b/pokegent/actions/field/targets.py
@@ -246,6 +246,33 @@ def _warp_noun(warp) -> str:
     }.get(warp.trigger or "step", "entrance")
 
 
+def _edge_seam(state: MapState, conn) -> tuple[int, int]:
+    """The source-map tile the avatar must leave from to cross this connection.
+
+    Each ROM connection carries an ``offset`` (the coordinate along the shared edge
+    where the destination map abuts). Two same-direction connections on one map can
+    overlap in direction but sit at different cumulative offsets -- e.g. Six Island
+    Water Path's three west connections at offsets 0 (Green Path), 40 (Six Island)
+    and 80 (Ruin Valley).  Walking west off the wrong row lands on the wrong map, so
+    an edge option must pin the exact seam it crosses.  The offset is expressed in
+    the local grid (0..height-1 for an E/W connection, 0..width-1 for N/S).
+    """
+    side = conn.direction
+    width = state.layout.width
+    height = state.layout.height
+    # For a N/S connection the offset runs along x; for E/W it runs along y.
+    along = conn.offset
+    if side == "W":
+        return (0, along)
+    if side == "E":
+        return (width - 1, along)
+    if side == "N":
+        return (along, 0)
+    if side == "S":
+        return (along, height - 1)
+    return (0, 0)
+
+
 def edge_targets(state: MapState) -> list[Target]:
     out = []
     for conn in state.connections:
         if conn.direction not in ("N", "S", "W", "E"):
             continue  # dive / emerge
         dest = pretty_map_name(conn.dest_name)
         side = {"N": "north", "S": "south", "W": "west", "E": "east"}[conn.direction]
+        seam = _edge_seam(state, conn)
         out.append(
             Target(
                 f"edge:{conn.direction}:{conn.dest_group}:{conn.dest_number}",
                 "edge",
                 "edge",
                 f"Leave the area to the {side}, toward {dest}",
                 (),
                 edge=conn.direction,
+                at=seam,
                 info={
                     "direction": conn.direction,
                     "dest": [conn.dest_group, conn.dest_number],
                     "dest_name": dest,
+                    "offset": conn.offset,
+                    "seam_x": seam[0],
+                    "seam_y": seam[1],
                 },
             )
         )

diff --git a/pokegent/actions/field/builder.py b/pokegent/actions/field/builder.py
--- a/pokegent/actions/field/builder.py
+++ b/pokegent/actions/field/builder.py
@@ -2874,11 +2874,21 @@ class FieldBuilder:
                 "dest_warp": info["dest_warp"],
             }
         if target.kind == "edge":
-            return TRAVEL_EDGE, {
+            args = {
                 "heading": info["direction"],
                 "dest_group": info["dest"][0],
                 "dest_number": info["dest"][1],
             }
+            seam_x = info.get("seam_x")
+            seam_y = info.get("seam_y")
+            # Multiple same-direction connections (Six Island Water Path: three west
+            # edges) collide unless the exact seam is carried so travel_edge walks
+            # off the correct ring tile (#501).  Without the seam the walk leaves via
+            # the nearest same-direction edge and lands on the wrong map.
+            if isinstance(seam_x, int) and isinstance(seam_y, int):
+                args["seam_x"] = seam_x
+                args["seam_y"] = seam_y
+            return TRAVEL_EDGE, args
         if target.kind == "npc":
             return TALK_TO, {"local_id": info["local_id"]}
         if target.kind == "item":
```

## Scope / open items
- Done: worktree + branch, RED (3 failing) pre-fix, GREEN (5 passing) post-fix, ruff
  clean, related suites pass, REPORT written.
- NOT done (per task limits): not pushed, not merged, no units restarted, no live run,
  no release dir touched.
- Follow-up (defense-in-depth, not required): make `plan_target` disambiguate edge moves
  on `dest_group/dest_number` rather than via `Target.at` alone. Current `at`-based pin
  is sufficient and minimal, reusing existing seam machinery.
