"""#505: an edge option must cross anywhere inside its connection's span.

Six Island Water Path (3,60) declares three west connections at offsets 0 (Green
Path), 40 (Six Island) and 80 (Ruin Valley).  ``_edge_seam`` pins each option to one
tile -- the raw offset, or the player's own row when it lies in the span (#504).
Those tiles can be rock: with the avatar standing at (15,55) the pinned rows are
0, 55 and 80, all unwalkable, while the navigator really crosses west at y=52/53
(Six Island span) and y=89 (Ruin Valley span).  ``plan_target``'s exact
``move.src == at`` filter then discarded every real crossing and the option showed
as ``no_path``; the agent never got an exit.

The fix matches edge moves by the connection's half-open span ``[offset, end)``
(the next larger same-direction offset, or the edge extent), keeping the pinned
seam only as a preference when it happens to be crossable.  A crossing that
belongs to a different connection's span must still not satisfy the wrong target.

Invented map data only; the connection rows mirror the real WaterPath header.
"""

from pokegent.actions.field import nav as N
from pokegent.actions.field.targets import edge_targets, plan_target
from pokegent.games.gen3.firered.maps import map_constants as K
from pokegent.games.gen3.firered.maps.map_schema import (
    ConnectionInfo,
    MapGrid,
    MapIdentity,
    MapLayoutInfo,
    MapState,
    PlayerPlacement,
)

# Real Sevii WaterPath connection rows (pret data/maps/SixIsland_WaterPath/map.json).
GREEN_PATH = (3, 59)
SIX_ISLAND = (3, 18)
RUIN_VALLEY = (3, 61)

WIDTH, HEIGHT = 24, 100
PLAYER = (15, 55)  # the live repro's surfing position
# Only these x=0 rows are walkable; everything else on the west edge is rock.
OPEN_WEST_ROWS = (52, 53, 89)  # 52/53 -> Six Island span, 89 -> Ruin Valley span

ROCK = K.MAPGRID_COLLISION_MASK  # undefined-free block with an impassable collision


def _identity():
    return MapIdentity(
        group=3,
        number=60,
        name="SixIsland_WaterPath",
        layout_id=1,
        region_section_id=0,
        map_type=0,
        map_type_name="route",
        weather=0,
        cave=0,
        floor_num=0,
        battle_type=0,
        music=0,
        biking_allowed=True,
        allow_escaping=True,
        allow_running=True,
        identity_verified=True,
    )


def _layout():
    return MapLayoutInfo(
        width=WIDTH,
        height=HEIGHT,
        border_width=6,
        border_height=6,
        border=(0,) * 36,
        primary_tileset=0,
        secondary_tileset=0,
        layout_ptr=0,
    )


def _player():
    x, y = PLAYER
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
        facing="W",
        elevation=0,
        object_event_id=0,
        avatar_flags=0,
        surfing=True,
        underwater=False,
        biking=False,
        controllable_flag=True,
        forced=False,
        moving=False,
        tile_transition_state=0,
        running_state=0,
    )


def _edge_state():
    cols = WIDTH + 2 * K.MAP_OFFSET
    rows = HEIGHT + 2 * K.MAP_OFFSET
    blocks = [0] * (rows * cols)  # fully walkable floor inside the map rect
    # Rock the whole west edge except the real scramble points.  The pinned seams
    # (x=0 at the player's row 55 and the raw offsets 0/80) are therefore unwalkable.
    for y in range(HEIGHT):
        if y in OPEN_WEST_ROWS:
            continue
        blocks[(y + K.MAP_OFFSET) * cols + (0 + K.MAP_OFFSET)] = ROCK
    return MapState(
        identity=_identity(),
        layout=_layout(),
        grid=MapGrid(columns=cols, rows=rows, blocks=tuple(blocks), attributes=((0, 0),)),
        player=_player(),
        connections=(
            ConnectionInfo(direction="W", offset=0, dest_group=GREEN_PATH[0],
                           dest_number=GREEN_PATH[1], dest_name="SixIsland_GreenPath",
                           knowledge="observed"),
            ConnectionInfo(direction="W", offset=40, dest_group=SIX_ISLAND[0],
                           dest_number=SIX_ISLAND[1], dest_name="SixIsland",
                           knowledge="observed"),
            ConnectionInfo(direction="W", offset=80, dest_group=RUIN_VALLEY[0],
                           dest_number=RUIN_VALLEY[1], dest_name="SixIsland_RuinValley",
                           knowledge="observed"),
        ),
    )


def _option(targets, option_id):
    return next(t for t in targets if t.option_id == option_id)


def test_edge_targets_expose_their_span():
    # The span is the disjoint slice of the border the connection owns, not one tile.
    six = _option(edge_targets(_edge_state()), "edge:W:3:18")
    assert (six.info["span_start"], six.info["span_end"]) == (40, 80)
    assert six.at == (0, 55)  # player's own row still preferred as the pin

    ruin = _option(edge_targets(_edge_state()), "edge:W:3:61")
    assert ruin.info["span_start"] == 80 and ruin.info["span_end"] > 89
    assert ruin.at == (0, 80)


def test_six_island_edge_plans_through_a_walkable_row_in_its_span():
    state = _edge_state()
    nav = N.Navigator(state)
    target = _option(edge_targets(state), "edge:W:3:18")
    plan = plan_target(nav, nav.search(), target)
    assert plan is not None, "Six Island edge must survive a rock-pinned seam"
    src_y = plan.moves[-1].src[1]
    assert src_y in (52, 53)  # real crossing, inside [40, 80)


def test_ruin_valley_edge_plans_through_the_shore_row_in_its_span():
    state = _edge_state()
    nav = N.Navigator(state)
    target = _option(edge_targets(state), "edge:W:3:61")
    plan = plan_target(nav, nav.search(), target)
    assert plan is not None, "Ruin Valley edge must survive a rock-pinned seam"
    assert plan.moves[-1].src == (0, 89)  # only crossing inside [80, extent)


def test_a_crossing_in_another_span_does_not_satisfy_the_wrong_target():
    # Green Path owns rows [0, 40); every one is rock here.  The walkable west
    # crossings at 52/53 and 89 belong to Six Island / Ruin Valley and must not be
    # borrowed to make the Green Path plan succeed.
    state = _edge_state()
    nav = N.Navigator(state)
    green = _option(edge_targets(state), "edge:W:3:59")
    assert plan_target(nav, nav.search(), green) is None
