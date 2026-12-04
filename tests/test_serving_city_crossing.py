"""Issue #56: a reach/map-arrival objective on ANOTHER map must still emit intra-map
walk-forward tiles so a city/interior frame can cross the current map instead of seam-pinging
(Cerulean -> Route 5, live-0030)."""
from dataclasses import replace

import pytest
from test_field_targets_hidden_flags import _state
from test_planner_fossil_step import _FakeGraph
from test_probe_primitives import snapshot

from pokegent.actions.field.builder import FieldBuilder
from pokegent.goals.models import MapArrival, Objective, Target
from pokegent.goals.validate import ResolvedObjective, ResolvedProbe, ResolvedTarget
from pokegent.navigation.adapter import NavigationAdapter, NavigationLookup
from pokegent.navigation.models import (
    NavigationEdge,
    NavigationNode,
    NavigationPlan,
    NavigationTarget,
)
from pokegent.options.registry import BuildContext
from pokegent.state.scenes import SceneResult


def _edge(kind, sg, sn, sx, sy, dg, dn, dx, dy, key) -> NavigationEdge:
    return NavigationEdge(
        stable_key=key,
        source=NavigationNode(sg, sn, sx, sy),
        destination=NavigationNode(dg, dn, dx, dy),
        kind=kind,
        cost=1,
    )


def _objective() -> Objective:
    return Objective(
        objective_id="reach_route5",
        revision=1,
        kind="reach",
        target=Target(map="Route5"),
        success_probes=(MapArrival(map="Route5"),),
    )


def _resolved() -> ResolvedObjective:
    return ResolvedObjective(
        objective=_objective(),
        target=ResolvedTarget(group=3, number=23),
        probes=(ResolvedProbe("map_arrival", map_key=(3, 23)),),
    )


def _plan(walk_count: int) -> NavigationPlan:
    start = NavigationNode(3, 3, 8, 22)
    target = NavigationTarget(3, 23)
    edges = [
        _edge("walk", 3, 3, 8, 22 - i, 3, 3, 8, 22 - i - 1, f"walk:{i}")
        for i in range(walk_count)
    ]
    # after the walk prefix the plan leaves the current map (connection / warp)
    edges.append(_edge("connection", 3, 3, 8, 22 - walk_count, 3, 23, 0, 0, "edge:N:3:23"))
    return NavigationPlan(start=start, target=target, cost=walk_count, route=tuple(edges))


def test_reach_target_on_other_map_still_emits_in_map_walk_tiles():
    plan = _plan(walk_count=9)
    tiles = FieldBuilder._in_map_forward_walk_tiles(
        plan, (3, 3), _resolved()
    )
    assert len(tiles) >= 5  # the walk prefix through the city is exposed
    # every tile is ON the current map (forward through the city)
    assert all(isinstance(x, int) and isinstance(y, int) for x, y in tiles)


def test_no_walk_prefix_yields_empty_tiles():
    plan = _plan(walk_count=0)  # plan immediately leaves the map
    tiles = FieldBuilder._in_map_forward_walk_tiles(plan, (3, 3), _resolved())
    assert tiles == ()


def test_no_resolved_or_no_route_is_empty():
    assert FieldBuilder._in_map_forward_walk_tiles(None, (3, 3), _resolved()) == ()
    plan = _plan(3)
    assert FieldBuilder._in_map_forward_walk_tiles(plan, (3, 3), None) == ()
    assert FieldBuilder._in_map_forward_walk_tiles(plan, (3, 3), _resolved())  # sanity


def test_leading_surf_edge_does_not_hide_walk_leg_toward_target():
    """Pinch lens (resolved on the SAME map): a surf/forced leg on the current map BEFORE the
    walk legs must not hide the walk legs that approach the target map's exit (live: One Island
    Kindle Road -> Mt Ember Exterior stranded pre-Ruby, only surf/bike offered)."""
    plan = _plan(walk_count=4)
    surf = _edge("surf", 3, 3, 8, 22, 3, 3, 8, 21, "surf:0")
    plan = replace(plan, route=(surf, *plan.route))
    tiles = FieldBuilder._in_map_forward_walk_tiles(plan, (3, 3), _resolved())
    assert len(tiles) >= 4  # the walk legs toward the exit are surfaced despite leading surf
    assert all(isinstance(x, int) and isinstance(y, int) for x, y in tiles)



def _crossing_frame():
    state = _state(())
    state = state.model_copy(update={"player": state.player.model_copy(update={
        "avatar_x": 0, "avatar_y": 4, "x": 0, "y": 4,
        "save_x": 0, "save_y": 4, "prev_x": 0, "prev_y": 4,
    })})
    points = ((0, 4), (1, 4), (2, 4), (3, 4), (3, 3), (3, 2))
    route = tuple(_edge("walk", 0, 0, *src, 0, 0, *dst, f"walk:{i}")
                  for i, (src, dst) in enumerate(zip(points, points[1:])))
    route += (_edge("connection", 0, 0, 3, 2, 3, 23, 0, 0, "exit"),)
    plan = NavigationPlan(NavigationNode(0, 0, 0, 4), NavigationTarget(3, 23), 6, route)
    adapter = NavigationAdapter(_FakeGraph(names={(0, 0): "DemoMap", (3, 23): "Route5"}))
    adapter.plan_result = lambda *_args, **_kwargs: NavigationLookup(plan)
    builder = FieldBuilder(field_menu=False, objectives=lambda _: _resolved(), navigation=adapter)
    ctx = BuildContext(snapshot=snapshot().model_copy(update={"map": state}),
        scene=SceneResult(scene_id="field.free", confidence=1, detector="invented"),
        goal_id=_objective().objective_id)
    return builder, ctx, plan


def test_crossing_offers_only_farthest_prefix_tile_as_first_route_step():
    builder, ctx, _ = _crossing_frame()
    draft = builder.build(ctx)
    tiles = [o for o in draft.options if o.id.startswith("tile:")]
    assert [o.id for o in tiles] == ["tile:3:2"]
    assert draft.options[0].id == "tile:3:2"
    assert tiles[0].facts["steps"] == 5
    assert tiles[0].facts["route_step"] is True
    assert tiles[0].facts["next_route_step"] is True
    assert tiles[0].executor_args == {"x": 3, "y": 2}


def test_unplannable_far_tile_keeps_only_next_prefix_tile():
    builder, ctx, _ = _crossing_frame()
    state = ctx.snapshot.map
    blocks = list(state.grid.blocks)
    blocks[(2 + 7) * 19 + 3 + 7] = 0xC00
    state = state.model_copy(update={"grid": state.grid.model_copy(
        update={"blocks": tuple(blocks)})})
    ctx = replace(ctx, snapshot=ctx.snapshot.model_copy(update={"map": state}))
    draft = builder.build(ctx)
    assert [o.id for o in draft.options if o.id.startswith("tile:")] == ["tile:1:4"]
    assert draft.options[0].facts["route_step"] is True


@pytest.mark.parametrize("kind", ["warp", "toggle", "field_move"])
def test_crossing_prefix_stops_before_nonwalk_edge(kind):
    builder, ctx, plan = _crossing_frame()
    route = (*plan.route[:2], replace(plan.route[2], kind=kind), *plan.route[3:])
    builder.navigation.plan_result = lambda *_a, **_k: NavigationLookup(replace(plan, route=route))
    draft = builder.build(ctx)
    assert [o.id for o in draft.options if o.id.startswith("tile:")] == ["tile:2:4"]


def test_same_map_objective_keeps_direct_target():
    builder, ctx, _ = _crossing_frame()
    resolved = replace(_resolved(), target=ResolvedTarget(group=0, number=0, x=2, y=2))
    builder.objectives = lambda _: resolved
    assert [o.id for o in builder.build(ctx).options if o.id.startswith("tile:")] == ["tile:2:2"]


def test_no_plan_offers_ordinary_local_walks_for_resolved_goal():
    # Icefall-1F / dead-border-nav contract (#502 onward): a resolved NON-hold goal
    # (here an off-map reach) with NavigationLookup(None) must NOT leave the player
    # frozen on walkable floor. The ordinary open-land 1-ring walk tiles are offered.
    builder, ctx, _ = _crossing_frame()
    builder.navigation.plan_result = lambda *_a, **_k: NavigationLookup(None)
    walk = [o for o in builder.build(ctx).options if o.id.startswith("tile:")]
    assert walk, "a resolved non-hold goal with no plan must still offer ordinary local walks"
    assert all(o.facts.get("distance", 0) <= 6 for o in walk)
