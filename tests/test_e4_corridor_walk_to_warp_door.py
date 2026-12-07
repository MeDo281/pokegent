"""Issue #576: a reach/map-arrival objective on the map behind a step-trigger door warp
must emit stepped walk-north tile options up the corridor to the door's ADJACENT tile,
instead of collapsing to a single far tile (or only the doomed one-shot warp).

Live incident: from Indigo Plateau E4 Pokemon Center 1F the objective to reach
PokemonLeague_LoreleisRoom emitted only a direct one-shot cave-entrance warp that sampled
to frame_limit/map_unchanged, because the long corridor (cost 26 walk north) was hidden.
The corridor must stay visible so the player approaches the door and the step warp fires
from the adjacent tile.
"""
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
        objective_id="reach_lorelei",
        revision=1,
        kind="reach",
        target=Target(map="PokemonLeague_LoreleisRoom"),
        success_probes=(MapArrival(map="PokemonLeague_LoreleisRoom"),),
    )


def _resolved() -> ResolvedObjective:
    # Off-map arrival target: no _objective_tiles on the current map, so the corridor is
    # surfaced only through the plan's in-map walk prefix.
    return ResolvedObjective(
        objective=_objective(),
        target=ResolvedTarget(group=1, number=75),
        probes=(ResolvedProbe("map_arrival", map_key=(1, 75)),),
    )


def _corridor_plan() -> NavigationPlan:
    start = NavigationNode(0, 0, 2, 4)
    target = NavigationTarget(1, 75)
    points = ((2, 4), (2, 3), (2, 2), (2, 1))
    edges = [
        _edge("walk", 0, 0, *src, 0, 0, *dst, f"walk:{i}")
        for i, (src, dst) in enumerate(zip(points, points[1:]))
    ]
    # the door warp fires standing on (2,1): its source is the approach tile on this map.
    edges.append(_edge("warp", 0, 0, 2, 1, 1, 75, 2, 0, "warp:0:0:1"))
    return NavigationPlan(start=start, target=target, cost=4, route=tuple(edges))


def _connection_plan() -> NavigationPlan:
    # A border connection exit (open-city crossing, issue #56): NOT a step-warp corridor.
    start = NavigationNode(0, 0, 2, 4)
    target = NavigationTarget(3, 23)
    edges = [
        _edge("walk", 0, 0, 2, 4, 0, 0, 2, 3, "walk:0"),
        _edge("walk", 0, 0, 2, 3, 0, 0, 2, 2, "walk:1"),
        _edge("connection", 0, 0, 2, 2, 3, 23, 0, 0, "edge:N:3:23"),
    ]
    return NavigationPlan(start=start, target=target, cost=3, route=tuple(edges))


def _frame(builder, plan, resolved):
    state = _state(())
    state = state.model_copy(update={"player": state.player.model_copy(update={
        "avatar_x": 2, "avatar_y": 4, "x": 2, "y": 4,
        "save_x": 2, "save_y": 4, "prev_x": 2, "prev_y": 4,
    })})
    builder.navigation.plan_result = lambda *_a, **_k: NavigationLookup(plan)
    builder.objectives = lambda _: resolved
    ctx = BuildContext(
        snapshot=snapshot().model_copy(update={"map": state}),
        scene=SceneResult(scene_id="field.free", confidence=1, detector="invented"),
        goal_id=_objective().objective_id,
    )
    return builder.build(ctx)


def _builder():
    adapter = NavigationAdapter(_FakeGraph(names={(0, 0): "DemoMap", (1, 75): "Lorelei"}))
    return FieldBuilder(field_menu=False, objectives=lambda _: _resolved(), navigation=adapter)


def test_step_warp_prefix_is_detected_as_corridor():
    plan = _corridor_plan()
    assert FieldBuilder._walk_prefix_ends_at_step_warp(plan, (0, 0)) is True


def test_connection_prefix_is_not_a_corridor():
    plan = _connection_plan()
    assert FieldBuilder._walk_prefix_ends_at_step_warp(plan, (0, 0)) is False


def test_in_map_walk_tiles_cover_the_corridor():
    plan = _corridor_plan()
    tiles = FieldBuilder._in_map_forward_walk_tiles(plan, (0, 0), _resolved())
    assert (2, 3) in tiles and (2, 2) in tiles and (2, 1) in tiles


def test_corridor_to_warp_door_emits_stepped_walk_tiles():
    """The corridor must stay visible: multiple walk-north tile options to the door, not
    a single far tile (which hides it behind a long one-shot WALK_TO) nor only the warp."""
    builder = _builder()
    draft = _frame(builder, _corridor_plan(), _resolved())
    tiles = [o for o in draft.options if o.id.startswith("tile:")]
    assert len(tiles) >= 2, [o.id for o in draft.options]
    ids = [o.id for o in tiles]
    assert ids[0].startswith("tile:2:"), ids  # the north corridor is the first route step
    assert "tile:2:2" in ids and "tile:2:1" in ids, ids


def test_connection_crossing_still_collapses_to_far_tile():
    """#56 regression: an open-city border crossing keeps the single-far-tile collapse."""
    builder = _builder()
    draft = _frame(builder, _connection_plan(), _resolved())
    tiles = [o for o in draft.options if o.id.startswith("tile:")]
    assert [o.id for o in tiles] == ["tile:2:2"]
