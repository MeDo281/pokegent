# HARDENING — engine_single_tile_reach (PR #542)

Edge-case regression hardening for the just-shipped `water_training_targets()` +
`serving.py` train broadening. All changes are **offline synthetic-map unit tests** (no ROM
needed) and one determinism hardening in `water_training_targets`. No `serving.py` behavior
was re-broadened; the authoritative rule (same-map or nameless = serves, different-map =
refuse) is asserted unchanged.

## Edge cases tested → pass/fail

| # | Edge case | Result | How it's covered |
|---|-----------|--------|------------------|
| 1 | Surfing player on a 1-tile pond (no 2nd reachable water tile) must NOT emit a self-pair reach; no crash; single-hop/tile path survives | **GREEN (already handled)** | `water_training_targets` returns `[]` via `len(reachable) < 2`; asserted in `test_water_training_targets.py` (parametrized 1-tile ponds) |
| 2 | Non-Surfing / non-Surf-capable-on-water player must never fire it | **GREEN (already handled)** | guard `if p is None or not p.surfing: return []`; asserted both on-water-on-foot and on-land |
| 3 | Run pole = the two farthest reachable water tiles (ordering correct), not arbitrary | **GREEN, +1 small fix (determinism)** | farthest span asserted globally AND exact L-shape pair `(0,1)-(2,3)` pinned |
| 4 | Different-map train goal must serve == FALSE (no over-serve across maps) | **GREEN (already handled)** | `serves_goal` returns False when `goal_map` set and `here != goal_map`; asserted incl. multi-clause text |
| 5 | Standing train goal with NO level/map target still serves the reach; multi-clause goal_text must not crash | **GREEN (already handled)** | `goal_map is None` → True; no goal-text parser exists in the serves path; asserted for bare and species-only standing goals plus the multi-clause string |

## Code changed

**`pokegent/actions/field/targets.py`** — `water_training_targets`: the farthest reachable
water pair is now chosen over `sorted(reachable)` (was a raw set iteration). This makes an
equidistant tie resolve to the printable/lexicographically-first pair instead of a
hash-order artifact, so the comm-itted Surf run target is deterministic. Farthest-span
selection itself was already correct (`>` over all pairs) and is unchanged. **This does not
alter the incident contract** — it still emits exactly one serving grass-kind `reach:`, just
with a stable pair on ties.

**`pokegent/navigation/serving.py`** — **no change** (the broadening stands exactly as
shipped; only crashes/misbehavior within the authoritative rule were the target, and none
existed).

## Tests added

- `tests/test_water_training_targets.py` — 7 tests, parametrized edge cases 1–3.
- `tests/test_train_serving_hardening.py` — 7 tests, edge cases 4–5 + same-map positive.

## Final status

- New hardening tests: **14 passed**.
- Touched sweep (field/surf/navigation/training/grass/cave/target/serving):
  **78 + 59 passed** (no failures).
- `tests/incidents/test_engine_single_tile_reach.py`: **skipped here** (no `FIRERED_ROM_PATH`
  in this worktree) — unchanged; the sorted() hardening provably keeps a serving grass reach
  so it remains pass-under-ROM.
- **ruff: all checks passed** on `targets.py`, `serving.py` and both new test files.

Outcome: all five edge cases are **GREEN**; four were already handled by the shipped fix and
are now locked in by regression tests, one (farthest-pair tie determinism) got a small
root-cause hardening.
