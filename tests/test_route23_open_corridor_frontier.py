"""Live 12-07 Route 23 -> Victory Road: an OPEN corridor crossing must surface a walk.

The party holds all 8 Kanto badges, so the Route 23 north badge-guard crossing toward Victory
Road is an AVAILABLE (met) corridor transition, not an unmet gate. When the wider available world
drains the objective allowance (the available search returns AVAILABLE_SEARCH_TRUNCATED_FACT) the
corridor-frontier fallback must still surface the walk/PROGRESS onto that open crossing --
otherwise the frame shows no north option and the E4 rematch is unreachable. Regression on the
#488/#489 corridor-frontier fallback.
"""

from test_planner_available_budget_fallback import GATE_REQUIREMENT
from test_planner_fossil_step import START, _FakeGraph, _resolved, _snapshot

from pokegent.navigation.adapter import NavigationAdapter
from pokegent.navigation.models import NavigationEdge, NavigationNode

ROUTE23_ARRIVAL = NavigationNode(1, 60, 5, 5)


def _graph(*, open_crossing: bool = True):
    """Two-map corridor with an open (met) or closed (unmet) crossing, plus a large available
    decoy region that drains the available search's allowance (live-0463 shape).
    """
    crossing = (
        NavigationEdge("bridge:60", START, ROUTE23_ARRIVAL, "warp", 2)
        if open_crossing
        else NavigationEdge(
            "gate:60", START, ROUTE23_ARRIVAL, "warp", 2, (GATE_REQUIREMENT,)
        )
    )
    region = [NavigationNode(1, 70, 1, i) for i in range(500)]
    edges = [crossing, NavigationEdge("decoy:70", START, region[0], "warp", 1)]
    edges += [
        NavigationEdge(f"step:{i}", region[i], region[i + 1], "walk", 1)
        for i in range(len(region) - 1)
    ]
    return _FakeGraph(edges, names={(1, 59): "Route 23", (1, 60): "Victory Road"})


def test_open_corridor_crossing_surfaces_a_walk_on_available_truncation():
    """Route 23 live shape: the open (met) crossing toward Victory Road must surface as a walkable
    step ('bridge:60') when the available search is reserve-truncated, not report no walk ahead."""
    adapter = NavigationAdapter(_graph(open_crossing=True))

    plan = adapter.plan(_snapshot(), _resolved(), objective_budget=300)

    assert plan is not None
    # The party can still step onto the open crossing toward Victory Road.
    assert [edge.stable_key for edge in plan.route] == ["bridge:60"]


def test_closed_corridor_crossing_still_names_the_walk():
    """The original unmet-gate case must keep working: walk up to the source of the closed
    corridor crossing (regression on #488/#489)."""
    adapter = NavigationAdapter(_graph(open_crossing=False))

    plan = adapter.plan(_snapshot(), _resolved(), objective_budget=300)

    assert plan is not None
    assert [edge.stable_key for edge in plan.route] == []
    assert "story var 0x4076 ge 4" in plan.unmet
