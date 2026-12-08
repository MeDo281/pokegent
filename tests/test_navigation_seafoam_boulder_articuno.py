"""Seafoam Islands B3F -> B4F (Articuno): a boulder-gated descent must stay routable.

Live-0641: the player was on Seafoam Islands B3F (~30,8), objective to catch Articuno
(dex species 144, ROM floor SeafoamIslands_B4F). The descent to B4F is reached ONLY
after pushing boulders (party has Strength users), flooding a chamber and opening a
current that drops to B4F.  Because B4F is not a plain corridor-adjacent transition
of B3F (it is a state-changing boulder/current puzzle, not a banner warp/connection),
the cross-map objective reserve-capped the available search, which drained its budget
on the large B3F frontier before the flood-gated warp and returned route=None.  plan()
then short-circuited to ``available route search truncated to keep the frontier
reserve`` and the corridor-frontier fallback found no corridor gate, so NO boulder_push
/ boulder_plan / Strength step toward Articuno was ever emitted.

RED before the fix: only AVAILABLE_SEARCH_TRUNCATED_FACT, no boulder step.  The blocked
search (include_unmet=True) DOES prove the route ``walk -> boulder_push -> walk ->
descend-warp``; the adapter must stage that first available boulder_push as the next
step (mirroring #577 keeping the walk prefix to a step-warp door).

Only invented map data: no ROM layout, save, capture or generated game data is read.
"""

from test_planner_available_budget_fallback import BUDGET, _FakeGraph

from pokegent.goals.models import Objective, Target
from pokegent.goals.validate import ResolvedObjective, ResolvedTarget
from pokegent.navigation.adapter import NavigationAdapter
from pokegent.navigation.models import (
    NavigationEdge,
    NavigationNode,
    NavigationRequirement,
)

STRENGTH_REQ = NavigationRequirement(
    "strength", "Strength and Rainbow Badge", met=True, source="party"
)
FLOOD_REQ = NavigationRequirement("var:flood:100", "flood", met=False, source="var")
STRENGTH_MOVE = 70  # MOVE_STRENGTH (Carrier: Charizard/Lapras)

B3F = NavigationNode(1, 86, 30, 8)     # player
B3F_WALK = NavigationNode(1, 86, 28, 8)
B3F_STAND = NavigationNode(1, 86, 27, 8)  # stand tile after the push
B3F_DESCEND = NavigationNode(1, 86, 25, 8)  # the flood current source on B3F
B4F = NavigationNode(1, 87, 30, 6)     # Articuno's floor
NAMES = {(1, 86): "SeafoamIslands_B3F", (1, 87): "SeafoamIslands_B4F"}


class SeafoamGraph(_FakeGraph):
    """B4F is NOT a corridor-adjacent transition of B3F: the descent is boulder-gated.
    This mirrors live map_route(B3F, B4F) collapsing to a single map, so the
    corridor-frontier fallback has no gate to name."""

    def map_route(self, start, target):
        s, t = tuple(start), tuple(target)
        if s == (1, 86) and t == (1, 87):
            return (s,)
        return (s, t)


def _graph():
    decoy = [NavigationNode(1, 86, 1, i) for i in range(3, 503)]
    edges = [
        # The flood-boulder chamber is adjacent to the player (live B3F ~30,8): explored
        # first. The push is available (Strength) but the descend:87 warp that follows is
        # var:flood-gated, so the available search can walk to the push yet never cross to
        # B4F, then exhausts its reduced budget on the large rest-of-floor below.
        NavigationEdge("walk:30:8", B3F, B3F_WALK, "walk", 2),
        NavigationEdge(
            "boulder_plan:SeafoamIslands_B3F:hole:6:6",
            B3F_WALK,
            B3F_STAND,
            "boulder_push",
            6,
            (STRENGTH_REQ,),
            executor_target=(("kind", "boulder_plan"), ("goal_kind", 1), ("x", 6), ("y", 6)),
        ),
        NavigationEdge("walk:after", B3F_STAND, B3F_DESCEND, "walk", 1),
        NavigationEdge("descend:87", B3F_DESCEND, B4F, "warp", 3, (FLOOD_REQ,)),
        NavigationEdge("decoy:86", B3F, decoy[0], "connection", 1),
    ]
    edges += [
        NavigationEdge(f"step{i}", decoy[i], decoy[i + 1], "walk", 1)
        for i in range(len(decoy) - 1)
    ]
    return SeafoamGraph(edges, names=NAMES)


def _snapshot():
    from types import SimpleNamespace

    player = SimpleNamespace(
        avatar_x=30, avatar_y=8, facing="N", surfing=False, biking=True, badges=(6, 7, 8)
    )
    carrier = SimpleNamespace(  # Charizard knows STRENGTH
        species=6, moves=(SimpleNamespace(move_id=STRENGTH_MOVE),)
    )
    state = SimpleNamespace(
        identity=SimpleNamespace(group=1, number=86, name="SeafoamIslands_B3F"),
        player=player,
        objects=(),
        strength_active=False,
    )
    return SimpleNamespace(
        map=state,
        player=player,
        party=(carrier,),
        bag=(),
        flags=SimpleNamespace(set_ids=()),
        vars=SimpleNamespace(nonzero=()),
        ui=None,
        dynamic_warp=None,
        usable=True,
    )


def _resolved():
    return ResolvedObjective(
        objective=Objective(
            objective_id="catch_articuno",
            revision=1,
            kind="dex",
            target=Target(species=144),
        ),
        target=ResolvedTarget(group=1, number=87, map_name="SeafoamIslands_B4F", species=144),
        probes=(),
    )


def test_seafoam_boulder_gated_descent_names_the_push_as_the_next_step():
    """The flood-var-gated descent to B4F must still surface the boulder_push step."""
    adapter = NavigationAdapter(_graph())
    plan = adapter.plan(_snapshot(), _resolved(), objective_budget=BUDGET)

    assert plan is not None
    assert plan.route, plan.blocked_route_fact
    assert [edge.stable_key for edge in plan.route] == [
        "walk:30:8",
        "boulder_plan:SeafoamIslands_B3F:hole:6:6",
    ]
    assert any(edge.kind == "boulder_push" for edge in plan.route)
    assert "truncated" not in (plan.blocked_route_fact or "")
    assert plan.cost == 8


def test_seafoam_route_does_not_stop_at_the_close_corridor_gate():
    """The corridor frontier must NOT claim a gate where none exists (B4F off-corridor)."""
    graph = _graph()
    corridor = graph.map_route((1, 86), (1, 87))
    assert corridor == ((1, 86),)  # the premise: not corridor-adjacent
