# REPORT — NAV_GAP: surf-gated interior grass silently dropped from `train` targets

- **Incident:** `20261204T225845.524565Z-NAV_GAP` (run `live-0568`, live objective
  `train_abra_55_then_e4` rev 2493)
- **Branch:** `hotfix/oneisland-surf-grass-reach` (from latest `origin/main`)
- **Base:** includes `#542` (water-training reach) and the `#544` door-in/out warp refusal fix
  (merged `origin/hotfix/warp-pingpong`); neither is regressed.
- **Status:** NOT pushed, NOT merged, NOT deployed. Ready for pg-lead review.

## Root cause

`grass_targets()` (pokegent/actions/field/targets.py) only surfaced a tall-grass patch when its
tiles were reached by the **on-foot land search** (`nav.search()`). Kindle Road's interior
tall-grass (map `3:45`) sits on the far side of Surf water: on-foot reachability from land
measures empty, so `grass_targets()` silently dropped the whole patch. With a `train` objective
targeting that grass, the field planner then offered only `edge:W`, `surf` and
`warp:3:45 needs_surf` — **no grass / walk reach onto the interior grass** — so the agent
churned on `edge:W`/`surf` instead of committing to the grind.

This is analogous to the water-training gap fixed in `#542`: a legitimately reachable training
zone was invisible to the planner. The engine already *does* prove Surf reachability elsewhere
(the `needs_surf` relaxation), so this was a coverage bug in which targets get *enumerated*,
not a navigation-definition bug.

## RED → GREEN proof

New offline regression file `tests/test_grass_surf_gated_reach.py` (synthetic 5×5 grid, no ROM,
pattern of `test_water_training_targets.py` / `test_field_targets_hidden_flags.py`):

- **RED** (before fix): `test_surf_gated_grass_surfaces_for_surf_capable_player` fails — with a
  Surf-capable land player, `grass_targets()` emits nothing even though the surf-augmented search
  reaches the interior grass `(3,1),(3,2)`.
- **GREEN** (after fix): same test passes; grass patch `(3,1),(3,2),(4,1),(4,2)` surfaces.
- Guard rails (all pass): surf-gated grass still dropped when the player is **not** Surf-capable
  or when no flag is passed; on-foot grass still surfaces regardless; genuinely walled-off grass
  (no water path) is **not** invented even when Surf-capable; the reachability probe is verified
  non-vacuous; the surfaced option's facts serve a standing (nameless) `train` objective.

## Change (smallest root-cause, ponytail)

`pokegent/actions/field/targets.py` — `grass_targets()` gained a keyword-only `surf_capable`
flag. When a ≥2-tile patch is not on-foot-reachable but the player is Surf-capable, reachability
is re-probed with the water relaxation (`Constraints(water=True)` — Surf alone unlocks the moat;
live blockers stay in, so a path past a second unrelated relaxation is never invented). Reachable
patches surface as before.

- `enumerate_targets()` forwards `surf_capable` (default `False` — no behaviour change for
  existing callers).
- `pokegent/actions/field/builder.py` passes `surf_capability(snap).available` at the training
  target enumeration.

**Legality is not loosened:** the surfaced surf-fenced patch still flows through `_option`'s
strict plan → `needs_surf` relaxation path, so it remains a real `needs_surf` diagnostic (an
UNAVAILABLE option, not a fabricated executable walk) until the player actually crosses the
moat. No legality checks were touched.

## Files changed

- `pokegent/actions/field/targets.py` — `grass_targets()` surf-reachability, `enumerate_targets()` flag
- `pokegent/actions/field/builder.py` — pass `surf_capable` from `surf_capability(snap).available`
- `tests/test_grass_surf_gated_reach.py` — new regression (7 tests) [new]
- `REPORT.md` — this file

(`REPORT.md`'s previous content was the merged `#544` door-warp report; the serving.py guard and
`test_train_standing_warp_refusal.py` from that base come in untouched via the merge.)

## CI results

| Check | Result |
|---|---|
| `ruff check pokegent/ tests/` | All checks passed |
| `compileall pokegent addons tools tests` | exit 0 |
| `tests/games/gen3/test_imports.py` | "All pokegent and addons modules imported" |
| focused sweep (nav/target/serving/field/grass/cave/water/train) | **85 passed** |
| full suite | **5009 passed, 90 skipped, 5 subtests passed** |

> Note on a bare `ruff check .`: this checkout reports errors, but only in **pre-existing,
> untracked** `cache/scratch/*.py` debug repro scripts left by an earlier child in this working
> copy. Those files are not committed and are absent from a fresh checkout, so the real PR's CI
> is unaffected — every committed source/test file is ruff-clean.

## In scope / not done

- Not pushed, not merged, not deployed; pg-lead reviews and merges.
- No live build/restart performed. The engine cannot cross the moat in one plan (it must walk to
  a shore, surf, then dismount onto the grass); this surfaces the goal and a `needs_surf`
  diagnostic so the decider can commit, rather than fabricating a single-step executable walk.
