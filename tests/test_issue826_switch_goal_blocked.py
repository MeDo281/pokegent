"""Issue #826: proven-unsolvable Strength switch goals carry the typed recovery reason.

A switch goal the planner has PROVEN impossible (search exhausted) gets
``facts["goal_blocked"] = "unsolvable_boulder_switch"`` on its diagnostic, mirroring the
warp-gate demote (``unsolvable_boulder_gate``). ``bound`` is unknown evidence and never
earns the typed verdict; a solvable plan stays a plain legal option. None of this touches
planner legality: the fact lives on an already-UNAVAILABLE diagnostic.

Acceptance controls from the issue: blocked destination / proven-impossible board
(unsolvable case below), bound exhaustion (bound case), ordinary solvable puzzle (plan case).
"""

from types import SimpleNamespace

from test_summit_strength_boulder import _armed_snapshot

import pokegent.actions.field.boulder_options as bo
from pokegent.actions.field.boulder_options import boulder_options
from pokegent.actions.field.boulders import Goal, NoPlan, Plan
from pokegent.options.models import Legality


class _Boulder:
    def __init__(self, xy, elevation=3):
        self.local_id = 1
        self.xy = tuple(xy)
        self.template_xy = tuple(xy)
        self.elevation = elevation
        self.spawned = True
        self.hidden = False
        self.hide_flag = None
        self.reveal_flag = None

    @property
    def displaced(self):
        return self.xy != self.template_xy


class _FakeWorld:
    """Minimal solver surface: one movable boulder, no real geometry (not needed for a
    switch-goal diagnostic: no exit demote runs for kind ``switch``)."""

    def initial(self):
        return ((0,), 0)

    def start_node(self):
        return (0, 0, 0)


def _plans(results, world):
    return SimpleNamespace(plans=lambda st, w, e: results, world=lambda st: world)


def _objective(map_key=(91, 7)):
    return SimpleNamespace(target=SimpleNamespace(map_key=map_key))


def _run(monkeypatch, results):
    monkeypatch.setattr(bo, "boulders", lambda st: [_Boulder((7, 10))])
    snap = _armed_snapshot()
    state = snap.map
    got = boulder_options(
        _plans(results, _FakeWorld()),
        snapshot=snap,
        state=state,
        options=[],
        objective=_objective(),
        graph=None,
    )
    assert len(got) == 1, got
    return got[0]


_SWITCH = Goal("switch", (4, 4))


def test_proven_unsolvable_switch_carries_typed_recovery_reason(monkeypatch):
    diag = _run(
        monkeypatch,
        {_SWITCH: NoPlan(goal=_SWITCH, reason="unsolvable", states=5000)},
    )

    assert diag.legality in (Legality.UNAVAILABLE, Legality.UNSUPPORTED), diag.legality
    assert not diag.chooseable
    assert diag.facts.get("reason") == "unsolvable", diag.facts
    assert diag.facts.get("goal_blocked") == "unsolvable_boulder_switch", diag.facts


def test_search_bound_switch_is_unknown_and_never_typed_blocked(monkeypatch):
    diag = _run(
        monkeypatch,
        {_SWITCH: NoPlan(goal=_SWITCH, reason="bound", states=5000)},
    )

    assert not diag.chooseable
    assert diag.facts.get("reason") == "search_bound", diag.facts
    assert diag.facts.get("goal_blocked") is None, diag.facts


def test_solvable_switch_stays_plain_legal_option(monkeypatch):
    plan = Plan(goal=_SWITCH, pushes=(), walk=0, states=1)
    option = _run(monkeypatch, {_SWITCH: plan})

    assert option.chooseable is True
    assert option.legality is Legality.LEGAL
    assert option.facts.get("reason") is None, option.facts
    assert option.facts.get("goal_blocked") is None, option.facts
