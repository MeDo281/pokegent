# REPORT — System One low_confidence rejects legal forward warps (low-latency loop blocker)

**Branch:** `hotfix/s1-warp-accept` (from `origin/main`)
**Scope:** `addons/system_one/hybrid.py` + new offline test `tests/test_hybrid_s1_warp_accept.py`
**Status:** RED → GREEN; no push/merge/deploy/restart performed.
**Note:** the pre-existing tracked `REPORT.md` belongs to the merged WARP_PINGPONG (#544)
fix and is left untouched; this is the report for the s1-warp-accept fix.

## Evidence (live run-events, run r-20261116T223744Z, 2026-12-03T20:01:06-20:01:33 UTC)

System One (provider `s`, the fast decision layer) emitted `outcome:rejected`
`escalation_reason:"low_confidence"` on three consecutive offered warp options:
`warp:7:5:1` (conf 0.1696, ms 4659), `warp:3:3:4` (conf 0.1978, ms 233),
`warp:3:3:4` (ms 425). Each was immediately followed by `outcome:waiting,provider:agent`
escalation — the fast layer threw the decision back to the slow agent prod-model,
blocking the low-latency loop with up to ~4.6 s of agent latency. This is exactly the
standing complaint: the fast layer should take navigation autonomously, not fall back to
slow Hermes.

This is distinct from the merged #542/#543/#544 fixes (those were about *which* options
are enumerated). This is the System One sampler / confidence gate rejecting an *offered*
legal warp.

## Root cause

In `HybridDecider.decide()` (`addons/system_one/hybrid.py`), the confidence gate escalated
on `low_confidence` unconditionally:

```python
escalate = ( ... or (veto_result is None and (confidence is None or confidence <= threshold)) )
```

The default `escalate_below_confidence` threshold is `0.35` (`self._thresholds["default"]`),
so the legal forward warps at conf 0.1696 / 0.1978 each fell below it and were handed to the
agent. The decision to take a legal warp the frame's own route facts name as the forward
step (`on_route:True` + `serves_goal:True`) is already deterministic — the pre-provider
admission `deterministic_route_step()` trusts exactly these facts. The model's low
*self-assessed* confidence is not evidence against the frame's deterministic route step, so
a legal warp that is the frame's single obvious forward step should be accepted by the fast
layer, not double-OR-spiralled to the agent.

Note: `deterministic_route_step()` runs *pre-provider* and only for the single uniquely
proven step in `field.free`. The live warps reached `decide()` because the frame had an
incidental competing alternative (which the deterministic admission refuses on), so they
fell through to the ordinary confidence gate. The fix closes that gap for the specific case
where the frame itself names exactly one forward-serving legal warp/edge.

## The fix (ponytail — smallest principled change)

`addons/system_one/hybrid.py`:

1. Extracted `low_confidence` into a named expression.
2. When a low, but present, confidence claim is a legal warp/edge that the frame itself
   marks `on_route` + `serves_goal` (the exact facts the deterministic admission trusts),
   is reversible and not high-risk, **and is the only forward-serving movement target** in
   the frame, the fast layer accepts it instead of escalating (`low_confidence = False`).
3. New guard `_frame_affirmed_forward_claim(frame, claim)` encodes the acceptance
   predicate. It is deliberately narrow:
   - requires `_warp_or_edge` shapes (door/ladder warp or map edge — the proven
     route-step shapes in `ROUTE_STEP_SHAPES`),
   - requires `Legality.LEGAL` — it never relabels legality or admits an illegal option,
   - refuses `Risk.HIGH` and irreversible moves,
   - requires `on_route is True` and `serves_goal is True` (frame facts, not model output),
   - refuses when a *second* forward-serving movement target exists (genuine ambiguity →
     still escalates),
   - only ever short-circuits an escalation; a low-confidence claim of anything else, or of
     an ambiguous/off-route/irreversible/high-risk warp, escalates exactly as before.

`confidence is None` still escalates (`system1_unavailable`) — only a present-but-low
confidence with frame-affirmed-forward facts is accepted. No legality is loosened; the
existing veto (`_route_step_veto`) and the #544 WARP_PINGPONG refusal run before this and
are untouched.

## RED → GREEN proof (offline/S1, no ROM)

New `tests/test_hybrid_s1_warp_accept.py`:

- `test_legal_obvious_forward_warp_is_accepted_at_low_confidence` — a `field.free` frame
  with one legal forward warp (`on_route`+`serves_goal`) plus the normal face/swap UI and
  an incidental high-risk off-route alternative (so deterministic admission refuses and the
  frame reaches `decide()`). System One returns the warp at confidence `0.20` (below the
  default 0.35). **RED before fix:** `choice.option_id == 'talk:7'` (agent handoff). **GREEN
  after:** `choice.option_id == 'warp:0:0:0'`, provider `system1`, `escalated False`, agent
  lane never consulted (`offers == []`).
- `test_low_confidence_irreversible_warp_still_escalates` — the same warp marked
  `irreversible` must **still** hand off to the agent (guard refuses it). Guards against
  over-loosening.

Both pass. The irreversible guard verifies the fix does not paper over protected cases.

## Verification

- New test file: 2 passed.
- Hybrid decision/veto/escalation/shadow/adaptive-gate sweep (9 files incl. new):
  **149 passed**.
- Serving/nav/target/water/grass/cave sweep: **124 passed**.
- `ruff check` on `addons/`, `pokegent/`, and the new test: **All checks passed**.
- Full suite `tests/`: **4999 passed, 90 skipped, 1 failed, 4 errors, 5 subtests** in 322 s.
  - The 1 failure (`test_system1_predispatch_cleanup[chunked-health]`) is a timing-sensitive
    abort-within-0.5 s test that passes in isolation both with and without this change —
    a full-suite-load flake, not caused by the fix.
  - The 4 errors (`test_wheel_packages_references.py`) are environmental and pre-existing:
    the venv has no `pip` (`No module named pip`), so wheel build/isolated tests fail on the
    unmodified base too. Unrelated to `hybrid.py`.

## Files changed

- `addons/system_one/hybrid.py` — low_confidence escalation accepts a frame-affirmed legal
  forward warp/edge via new `_frame_affirmed_forward_claim` guard.
- `tests/test_hybrid_s1_warp_accept.py` — new RED→GREEN regression tests (new).
- `REPORT-s1-warp-accept.md` — this report (new; committed REPORT.md left untouched).

## Compliance

- No push/merge/deploy/restart (per task).
- No ROM or ROM-derived data; no private paths/hosts/secrets in commits.
- Legality not loosened: the guard requires `Legality.LEGAL` and already-offered options.
