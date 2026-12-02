"""Live-0463: the available search alone drained the objective allowance.

SixIsland_RuinValley -> Icefall Cave: every decision logged ``plan_budget_exceeded`` with
``phase=available explored=75000 limit=75000`` and the frame carried only the budget fact, so
the agent wandered.  The closed gate is cheap to reach on the map corridor; the allowance was
spent expanding the much larger available world around it.  The available phase now keeps the
same frontier reserve the blocked phase keeps (#488/#489), and the corridor-frontier fallback
must run for its truncation fact so the frame still names the walk to the gate.
"""

from test_planner_fossil_step import START, _FakeGraph, _resolved, _snapshot

import pokegent.navigation.planner as planner_module
from pokegent.events import EventType, MemoryEventLog
from pokegent.navigation.adapter import NavigationAdapter
from pokegent.navigation.models import NavigationEdge, NavigationNode, NavigationRequirement

FACT = planner_module.OBJECTIVE_FRAME_BUDGET_FACT
GATE_REQUIREMENT = NavigationRequirement("var", "story var 0x4076 ge 4", False, "ram")
APPROACH = NavigationNode(1, 59, 11, 8)
ARRIVAL = NavigationNode(1, 60, 5, 5)
DECOY = NavigationNode(1, 70, 1, 0)
NAMES = {(1, 59): "RuinValley", (1, 60): "IcefallCave", (1, 70): "RuinValley_Grass"}
BUDGET = 300


def _decoy_edges(size: int = 400):
    """A cheap off-corridor region: the available search wanders here, the corridor does not."""
    region = [DECOY] + [NavigationNode(1, 70, 1, index) for index in range(1, size)]
    edges = [
        NavigationEdge("edge:E:70:1", START, DECOY, "connection", 1),
    ]
    edges += [
        NavigationEdge(f"step:{index}", region[index], region[index + 1], "walk", 1)
        for index in range(len(region) - 1)
    ]
    return edges


def _graph(*, gate_offset: int):
    edges = [
        NavigationEdge("walk:11:8", START, APPROACH, "walk", 4),
        *_decoy_edges(),
    ]
    # The gate sits ``gate_offset`` tiles along the corridor map, then crosses to the target.
    source = APPROACH
    for index in range(gate_offset):
        step = NavigationNode(1, 59, 12 + index, 8)
        edges.append(NavigationEdge(f"corridor:{index}", source, step, "walk", 1))
        source = step
    edges.append(NavigationEdge("gate:60", source, ARRIVAL, "warp", 2, (GATE_REQUIREMENT,)))
    return _FakeGraph(edges, names=NAMES)


def test_available_truncation_keeps_a_reserve_for_the_corridor_frontier():
    """RED before the fix: the available exhaustion returned only the budget fact (no plan)."""
    graph = _graph(gate_offset=0)

    plan = NavigationAdapter(graph).plan(_snapshot(), _resolved(), objective_budget=BUDGET)

    assert plan is not None
    assert [edge.stable_key for edge in plan.route] == ["walk:11:8"]
    assert plan.cost == 4
    assert plan.unmet == ("story var 0x4076 ge 4",)
    assert "story var 0x4076 ge 4" in (plan.blocked_route_fact or "")


def test_frontier_exhaustion_names_the_phase_that_spent_the_allowance():
    """The single objective event stays, now naming the phase that actually ran out."""
    events = MemoryEventLog("synthetic")
    adapter = NavigationAdapter(_graph(gate_offset=40), events=events)

    result = adapter.plan_result(_snapshot(), _resolved(), objective_budget=BUDGET)

    assert result.plan is None and result.unknown_reason == FACT
    [record] = events.of_type(EventType.PLAN_BUDGET_EXCEEDED)
    details = dict(record.details)
    assert record.public_visibility is True
    assert details["scope"] == "objective"
    assert details["phase"] == "corridor"
    assert details["explored"] == details["limit"] == BUDGET
