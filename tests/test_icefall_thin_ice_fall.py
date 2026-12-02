"""Icefall Cave 1F thin ice: crack a tile twice and fall to B1F at the same tile.

pret facts (src/field_tasks.c ``sIcefallCaveIceCoords``, ``SetIcefallCaveIceCoords``):
map group 1 number 111 sets ``STEP_CB_ICE``.  Stepping onto thin ice (MB_THIN_ICE)
turns that tile into cracked ice (MB_CRACKED_ICE); stepping onto a cracked tile
breaks it, plays ``warphole`` to FOUR_ISLAND_ICEFALL_CAVE_B1F (1,112) and puts the
player on the SAME map-local x,y.  Crossing thin ice once is ordinary walking.

Invented map data only: no ROM tables, names or captured snapshots.
"""

from types import SimpleNamespace

from test_probe_primitives import snapshot

from pokegent.actions._exec.models import Tap
from pokegent.actions._exec.registry import StepContext
from pokegent.actions.field import macros, thin_ice, verify
from pokegent.actions.field.builder import FieldBuilder
from pokegent.games.gen3.firered.maps.map_behaviors import MB, behavior_info, blocks_side
from pokegent.games.gen3.firered.maps.map_motion import predict_step
from pokegent.games.gen3.firered.maps.map_schema import (
    MapGrid,
    MapIdentity,
    MapLayoutInfo,
    MapState,
    PlayerPlacement,
    WarpInfo,
)
from pokegent.navigation.capabilities import CapabilityState
from pokegent.navigation.graph import NavigationGraph, NavigationNode
from pokegent.navigation.models import NavigationTarget
from pokegent.navigation.planner import NavigationPlanner
from pokegent.options.registry import BuildContext
from pokegent.pipeline import Observation
from pokegent.state.scenes import SceneResult

ICEFALL_1F = (1, 111)
ICEFALL_B1F = (1, 112)
OTHER_MAP = (1, 113)

NORMAL, THIN, CRACKED, LADDER = 1, 2, 3, 4
_TILES = {
    NORMAL: MB["MB_NORMAL"],
    THIN: MB["MB_THIN_ICE"],
    CRACKED: MB["MB_CRACKED_ICE"],
    LADDER: MB["MB_LADDER"],
}


class _Provider:
    """The real behavior table; only the ROM-backed readers are stubbed."""

    def behavior_info(self, behavior):
        return behavior_info(behavior)

    def blocks_side(self, behavior, direction):
        return blocks_side(behavior, direction)

    def puzzle_for(self, state):
        return None


def _identity(map_key, name):
    return MapIdentity(
        group=map_key[0],
        number=map_key[1],
        name=name,
        layout_id=1,
        region_section_id=0,
        map_type=0,
        map_type_name="underground",
        weather=0,
        cave=1,
        floor_num=0,
        battle_type=0,
        music=0,
        biking_allowed=False,
        allow_escaping=True,
        allow_running=True,
        identity_verified=True,
    )


def _layout():
    return MapLayoutInfo(
        width=7,
        height=7,
        border_width=1,
        border_height=1,
        border=(0,),
        primary_tileset=0,
        secondary_tileset=0,
        layout_ptr=0,
    )


def _player(x, y, facing="S"):
    return PlayerPlacement(
        save_x=x,
        save_y=y,
        avatar_x=x,
        avatar_y=y,
        prev_x=x,
        prev_y=y,
        x=x,
        y=y,
        position_consistent=True,
        facing=facing,
        elevation=0,
        object_event_id=0,
        avatar_flags=0,
        surfing=False,
        underwater=False,
        biking=False,
        controllable_flag=True,
        forced=False,
        moving=False,
        tile_transition_state=0,
        running_state=0,
    )


def _state(
    map_key=ICEFALL_1F,
    name="FourIsland_IcefallCave_1F",
    *,
    thin=(),
    cracked=(),
    ladders=(),
    player=(3, 2),
    facing="S",
    warps=(),
):
    columns = rows = 7 + 14  # the game's 7-tile backup ring on each side
    blocks = [0x3FF] * (columns * rows)
    for y in range(7):
        for x in range(7):
            blocks[(y + 7) * columns + x + 7] = NORMAL
    for x, y in thin:
        blocks[(y + 7) * columns + x + 7] = THIN
    for x, y in cracked:
        blocks[(y + 7) * columns + x + 7] = CRACKED
    for x, y in ladders:
        blocks[(y + 7) * columns + x + 7] = LADDER
    return MapState(
        identity=_identity(map_key, name),
        layout=_layout(),
        grid=MapGrid(
            columns=columns,
            rows=rows,
            blocks=tuple(blocks),
            attributes=tuple(_TILES.items()),
        ),
        player=_player(*player, facing),
        warps=tuple(warps),
    )


def _ladder(index, x, y, dest_warp):
    return WarpInfo(
        index=index,
        x=x,
        y=y,
        elevation=0,
        dest_group=ICEFALL_1F[0],
        dest_number=ICEFALL_1F[1],
        dest_name="FourIsland_IcefallCave_1F",
        dest_warp_id=dest_warp,
        dynamic=False,
        tile_behavior=MB["MB_LADDER"],
        tile_kind="ladder",
        trigger="step",
        trigger_direction=None,
    )


def _b1f():
    # The ladder at (2,2) returns to the 1F warp row at (2,2).
    return _state(
        ICEFALL_B1F,
        "FourIsland_IcefallCave_B1F",
        ladders=((2, 2),),
        warps=(_ladder(0, 2, 2, 0),),
    )


def _graph(state_1f, b1f=None):
    return NavigationGraph(
        {ICEFALL_1F: state_1f, ICEFALL_B1F: b1f or _b1f()},
        provider=_Provider(),
    )


def _fall_edges(graph, node):
    return [edge for edge in graph.edges_from(node) if edge.kind == "fall"]


# -- navigation ------------------------------------------------------------------------------------


def test_thin_ice_has_a_composite_fall_edge_to_b1f():
    state = _state(thin=((2, 2),))
    graph = _graph(state)
    edges = _fall_edges(graph, NavigationNode(*ICEFALL_1F, 1, 2, 0))

    assert len(edges) == 1
    edge = edges[0]
    assert edge.destination.map_key == ICEFALL_B1F
    assert (edge.destination.x, edge.destination.y) == (2, 2)
    assert edge.cost == 3  # enter, step back, enter again
    target = edge.target_dict()
    assert target["kind"] == "fall"
    assert tuple(target["at"]) == (2, 2)
    assert tuple(target["source"]) == (1, 2)
    assert target["direction"] == "E"


def test_walking_across_thin_ice_once_stays_an_ordinary_walk():
    state = _state(thin=((2, 2),))
    graph = _graph(state)
    walk = graph._step_edge(state, NavigationNode(*ICEFALL_1F, 1, 2, 0), "E", _caps(), live=None)

    assert walk is not None
    assert walk.kind == "walk"
    assert walk.destination.map_key == ICEFALL_1F
    assert (walk.destination.x, walk.destination.y) == (2, 2)


def test_a_cracked_tile_is_never_floor_and_falls_in_one_step():
    state = _state(cracked=((2, 2),))
    graph = _graph(state)
    node = NavigationNode(*ICEFALL_1F, 1, 2, 0)

    assert graph._step_edge(state, node, "E", _caps(), live=None) is None
    edges = _fall_edges(graph, node)
    assert len(edges) == 1
    assert edges[0].cost == 1
    assert edges[0].destination.map_key == ICEFALL_B1F
    assert (edges[0].destination.x, edges[0].destination.y) == (2, 2)


def test_thin_ice_on_another_map_keeps_ordinary_floor():
    state = _state(OTHER_MAP, "Invented_Other", thin=((2, 2),))
    graph = NavigationGraph({OTHER_MAP: state, ICEFALL_B1F: _b1f()}, provider=_Provider())
    node = NavigationNode(*OTHER_MAP, 1, 2, 0)

    assert _fall_edges(graph, node) == []
    walk = graph._step_edge(state, node, "E", _caps(), live=None)
    assert walk is not None and walk.kind == "walk"


def test_planner_routes_through_the_fall_to_b1f():
    state = _state(thin=((2, 2),))
    graph = _graph(state)
    plan = NavigationPlanner(graph).plan(
        NavigationNode(*ICEFALL_1F, 3, 2, 0), NavigationTarget(*ICEFALL_B1F, 2, 2)
    )

    assert plan.reachable
    assert plan.route
    fall = [edge for edge in plan.route if edge.kind == "fall"]
    assert len(fall) == 1
    assert fall[0].destination.map_key == ICEFALL_B1F
    assert (fall[0].destination.x, fall[0].destination.y) == (2, 2)


def test_thin_ice_without_a_safe_retreat_tile_has_no_fall_edge():
    # A thin tile whose only neighbour is also thin cannot be cracked twice safely.
    state = _state(thin=((2, 2), (3, 2)))
    graph = _graph(state)
    edges = _fall_edges(graph, NavigationNode(*ICEFALL_1F, 3, 2, 0))

    # From (3,2) east onto (4,2) is ordinary floor; west onto (2,2) would need the
    # cracked (3,2) as the retreat tile, so the composite fall is refused.
    assert all(tuple(edge.target_dict()["source"]) != (3, 2) for edge in edges)
    assert all(tuple(edge.target_dict()["at"]) != (2, 2) for edge in edges)


def _caps():
    return CapabilityState()


# -- field option + executor + verifier -----------------------------------------------------------


def _snapshot(state):
    base = snapshot()
    return base.model_copy(update={"map": state})


def _options(state):
    draft = FieldBuilder(field_menu=False).build(
        BuildContext(
            snapshot=_snapshot(state),
            scene=SceneResult(scene_id="field.free", confidence=1, detector="synthetic"),
        )
    )
    return draft.options


def _fall_options(state):
    return [
        option for option in _options(state) if option.facts.get("target", {}).get("kind") == "fall"
    ]


def test_option_breaks_thin_ice_and_drops_to_b1f():
    state = _state(thin=((2, 2),), player=(3, 2), facing="W")
    options = _fall_options(state)

    assert len(options) == 1
    option = options[0]
    assert option.chooseable
    assert option.id == "fall:1:111:2:2"
    assert option.executor_ref == "field.break_ice"
    assert dict(option.executor_args) == {
        "x": 2,
        "y": 2,
        "source_x": 3,
        "source_y": 2,
        "direction": "W",
        "dest_group": 1,
        "dest_number": 112,
    }
    assert option.postcondition_ref == "field.thin_ice_fall_done"
    target = option.facts["target"]
    assert target["kind"] == "fall"
    assert tuple(target["at"]) == (2, 2)
    assert tuple(target["dest"]) == ICEFALL_B1F
    assert "Break the ice" in option.label


def test_option_is_offered_for_an_already_cracked_tile():
    state = _state(cracked=((2, 2),), player=(3, 2), facing="W")
    options = _fall_options(state)

    assert len(options) == 1
    assert dict(options[0].executor_args)["direction"] == "W"


def test_option_absent_on_another_map():
    state = _state(OTHER_MAP, "Invented_Other", thin=((2, 2),), player=(3, 2), facing="W")
    assert _fall_options(state) == []


def test_option_absent_when_the_tile_is_not_ice():
    state = _state(player=(3, 2), facing="W")
    assert _fall_options(state) == []


def test_planned_fall_edge_matches_the_offered_option():
    from pokegent.navigation.adapter import NavigationAdapter

    state = _state(thin=((2, 2),), player=(3, 2), facing="W")
    graph = _graph(state)
    adapter = NavigationAdapter(graph)
    edge = next(
        edge
        for edge in graph.edges_from(NavigationNode(*ICEFALL_1F, 3, 2, 0))
        if edge.kind == "fall"
    )
    option = _fall_options(state)[0]

    assert adapter._option_key_for_edge(edge) == option.id
    assert adapter._option_key(option) == option.id
    assert adapter._matches(option, edge, plan=None)


def test_option_absent_without_a_safe_neighbour():
    # Thin ice fully enclosed by walls: no walkable approach tile.
    state = _state(thin=((2, 2),), player=(3, 2), facing="W")
    blocks = list(state.grid.blocks)
    columns = state.grid.columns
    for x, y in ((1, 2), (3, 2), (2, 1), (2, 3)):
        blocks[(y + 7) * columns + x + 7] = 0x400 | NORMAL  # collision bit
    state = state.model_copy(
        update={"grid": state.grid.model_copy(update={"blocks": tuple(blocks)})}
    )
    assert _fall_options(state) == []


def test_executor_and_verifier_are_registered():
    refs = {spec.ref for spec in macros.executor_specs()}
    assert thin_ice.BREAK_ICE in refs
    specs = {spec.ref: spec for spec in verify.verifier_specs()}
    assert thin_ice.PC_FALL_DONE in specs


def test_verifier_requires_b1f_at_the_same_tile():
    spec = {s.ref: s for s in verify.verifier_specs()}[thin_ice.PC_FALL_DONE]
    args = {"x": 2, "y": 2, "dest_group": 1, "dest_number": 112}

    landed = SimpleNamespace(
        after=_snapshot(_state(ICEFALL_B1F, "FourIsland_IcefallCave_B1F", player=(2, 2))),
        args=args,
    )
    wrong_tile = SimpleNamespace(
        after=_snapshot(_state(ICEFALL_B1F, "FourIsland_IcefallCave_B1F", player=(3, 2))),
        args=args,
    )
    still_up = SimpleNamespace(after=_snapshot(_state(thin=((2, 2),))), args=args)

    assert spec.predicate(landed) is True
    assert spec.predicate(wrong_tile) is False
    assert spec.predicate(still_up) is False


# -- executor step sequence ------------------------------------------------------------------------


def _walk_to_fall(state, option):
    """Drive the break-ice macro over a simulated map grid.

    The simulation cracks thin ice when stepped on and warps to B1F when the player
    steps onto a cracked tile, which is the ROM's own field behaviour.
    """
    context = StepContext(
        option=option,
        args=dict(option.executor_args),
        frame=None,
        snapshot=_snapshot(state),
        scene=SceneResult(scene_id="field.free", confidence=1, detector="synthetic"),
    )
    generator = macros.FieldMacros().break_ice(context)
    buttons = []
    current = state

    def observe(map_state):
        return Observation(context.snapshot.model_copy(update={"map": map_state}), context.scene)

    try:
        step = next(generator)
        for _ in range(40):
            if isinstance(step, Tap):
                buttons.append(step.buttons)
                direction = {"up": "N", "down": "S", "left": "W", "right": "E"}[step.buttons]
                player = current.player
                if step.hold_frames <= 4:  # a turn tap only
                    current = current.model_copy(
                        update={"player": player.model_copy(update={"facing": direction})}
                    )
                elif player.facing != direction:
                    current = current.model_copy(
                        update={"player": player.model_copy(update={"facing": direction})}
                    )
                else:
                    prediction = predict_step(current, direction)
                    assert prediction.walks
                    x, y = prediction.end_xy
                    info = behavior_info(current.behavior(x, y))
                    if info.kind == "thin_ice":
                        blocks = list(current.grid.blocks)
                        columns = current.grid.columns
                        blocks[(y + 7) * columns + x + 7] = CRACKED
                        current = current.model_copy(
                            update={
                                "grid": current.grid.model_copy(update={"blocks": tuple(blocks)}),
                                "player": player.model_copy(
                                    update={
                                        "x": x,
                                        "y": y,
                                        "avatar_x": x,
                                        "avatar_y": y,
                                        "save_x": x,
                                        "save_y": y,
                                        "prev_x": x,
                                        "prev_y": y,
                                        "facing": direction,
                                    }
                                ),
                            }
                        )
                    elif info.kind == "cracked_ice":
                        current = _b1f().model_copy(update={"player": _player(x, y, direction)})
                    else:
                        current = current.model_copy(
                            update={
                                "player": player.model_copy(
                                    update={
                                        "x": x,
                                        "y": y,
                                        "avatar_x": x,
                                        "avatar_y": y,
                                        "save_x": x,
                                        "save_y": y,
                                        "prev_x": x,
                                        "prev_y": y,
                                        "facing": direction,
                                    }
                                )
                            }
                        )
            step = generator.send(observe(current))
    except StopIteration:
        pass
    finally:
        generator.close()
    return buttons, current


def test_break_ice_macro_cracks_steps_back_and_drops():
    state = _state(thin=((2, 2),), player=(3, 2), facing="W")
    option = _fall_options(state)[0]

    buttons, final = _walk_to_fall(state, option)

    assert buttons == ["left", "right", "right", "left", "left"]
    assert (final.identity.group, final.identity.number) == ICEFALL_B1F
    assert (final.player.avatar_x, final.player.avatar_y) == (2, 2)


def test_break_ice_macro_fails_closed_when_the_live_tile_is_not_ice():
    state = _state(thin=((2, 2),), player=(3, 2), facing="W")
    option = _fall_options(state)[0]
    option = option.model_copy(
        update={"executor_args": {**dict(option.executor_args), "x": 4, "y": 4}}
    )

    buttons, final = _walk_to_fall(state, option)

    assert buttons == []
    assert (final.identity.group, final.identity.number) == ICEFALL_1F
