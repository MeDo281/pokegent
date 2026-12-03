"""#501: several same-direction ROM connections must not collapse in the plan.

Six Island Water Path (group 3, num 60) declares three west (left) connections at
different y-offsets: Green Path (offset 0, group 3 num 59), Six Island (offset 40,
group 3 num 18) and Ruin Valley (offset 80, group 3 num 61).  ``edge_targets``
surfaces all three as distinct ``edge:W:<g>:<n>`` options, but ``plan_target`` for
an ``edge`` final stopped on ``move.connection == direction`` alone, so every W
option resolved to the nearest west ring tile -- the Six Island seam -- instead of
the one that actually leads to the chosen destination.  Walking west then lands on
byte Six Island (group 3 num 18) and the verification postcondition fails
(``E_POSTCONDITION_NOT_MET`` / ``field.edge_done``).

The fix pins each edge option to the seam tile it must cross off, so walking west
for the Ruin Valley option leaves through the offset-80 edge and lands in
SixIsland_RuinValley (group 3 num 61) -- verified against the pret map tables, not
a guess.

Invented map data only; the connection row mirrors the real WaterPath header
(three west connections at offsets 0/40/80 with their real destination ids).
"""

from pokegent.actions.field import nav as N
from pokegent.actions.field.targets import edge_targets, plan_target
from pokegent.games.gen3.firered.maps.map_schema import (
    ConnectionInfo,
    MapGrid,
    MapIdentity,
    MapLayoutInfo,
    MapState,
    PlayerPlacement,
)

# Real Sevii WaterPath connections (pret data/maps/SixIsland_WaterPath/map.json).
# GreenPath (g3 n59) @0, SixIsland base (g3 n18) @40, RuinValley (g3 n61) @80.
GREEN_PATH = (3, 59)
SIX_ISLAND = (3, 18)
RUIN_VALLEY = (3, 61)

WIDTH, HEIGHT = 13, 85  # tall west edge, like the real 24x100 WaterPath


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


def _layout(height=None):
    height = height or HEIGHT
    return MapLayoutInfo(
        width=WIDTH,
        height=height,
        border_width=6,
        border_height=6,
        border=(0,) * 36,
        primary_tileset=0,
        secondary_tileset=0,
        layout_ptr=0,
    )


def _player(x=6, y=40):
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
        surfing=False,
        underwater=False,
        biking=False,
        controllable_flag=True,
        forced=False,
        moving=False,
        tile_transition_state=0,
        running_state=0,
    )


def _edge_state(player=None, height=None):
    """Tall open map whose only exits are three west connections at y 0/40/80."""
    h = height or HEIGHT
    rows = h + 14
    cols = WIDTH + 14
    blocks = [0] * (rows * cols)  # fully walkable floor inside the map rect
    state = MapState(
        identity=_identity(),
        layout=_layout(height=h),
        grid=MapGrid(columns=cols, rows=rows, blocks=tuple(blocks), attributes=((0, 0),)),
        player=player if player is not None else _player(),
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
    return state


def _option(targets, option_id):
    return next(t for t in targets if t.option_id == option_id)


def test_three_same_direction_edges_are_distinct_options():
    targets = edge_targets(_edge_state())
    ids = [t.option_id for t in targets if t.kind == "edge"]
    # Option ids are already keyed by destination, so this was never the collapse.
    assert ("edge:W:3:59" in ids and "edge:W:3:18" in ids and "edge:W:3:61" in ids)


def test_ruin_valley_edge_target_pins_the_offset_80_seam():
    target = _option(edge_targets(_edge_state()), "edge:W:3:61")
    # A plain west walk surfaces no explicit seam; planning alone cannot
    # tell it apart from the Six Island (offset 40) seam -> this asserts the fix.
    assert target.at == (0, 80)


def test_ruin_valley_plan_walks_off_the_offset_80_west_edge():
    state = _edge_state()
    nav = N.Navigator(state)
    target = _option(edge_targets(state), "edge:W:3:61")
    plan = plan_target(nav, nav.search(), target)
    assert plan is not None
    # The final move must step off the source map at y == 80 (Ruin Valley), not at
    # the player's own row (y == 40, which is the Six Island seam).  Without the
    # seam the plan stops on the nearest west ring tile and lands on Six Island.
    assert plan.moves[-1].src == (0, 80)


def test_six_island_plan_walks_off_its_own_offset_40_seam():
    state = _edge_state()
    nav = N.Navigator(state)
    target = _option(edge_targets(state), "edge:W:3:18")
    plan = plan_target(nav, nav.search(), target)
    assert plan is not None and plan.moves[-1].src == (0, 40)


def test_green_path_plan_walks_off_the_offset_0_seam():
    state = _edge_state()
    nav = N.Navigator(state)
    target = _option(edge_targets(state), "edge:W:3:59")
    plan = plan_target(nav, nav.search(), target)
    assert plan is not None and plan.moves[-1].src == (0, 0)


# -- player already on the walkable Ruin Valley shore (row 89), west of the raw offset 80 ----
# graph.py #503 computes the crossing at the tile whose west step lands inside the destination
# map: for RuinValley (offset 80, dest height 40) the source rows are [80, 120).  The walkable
# shore the avatar reaches and faces west from is row y=89, NOT the header offset 80 (rows
# 80..88 map into a Ruin Valley wall).  _edge_seam must not pin the seam to the raw offset or
# plan_target's move.src == seam check drops every crossing and the edge option vanishes.
def test_ruin_valley_plan_crosses_at_the_walkable_shore_row_89():
    # Tall enough that row 89 is a walkable map row (the Ruin Valley shore), connected to the
    # rest of the body so the avatar can reach the lower seams too.
    state = _edge_state(player=_player(x=0, y=89), height=140)
    nav = N.Navigator(state)
    targets = edge_targets(state)

    ruin = _option(targets, "edge:W:3:61")
    assert ruin.at == (0, 89)  # the live shore row, not the header offset 80
    plan = plan_target(nav, nav.search(), ruin)
    assert plan is not None, "Ruin Valley edge option must not be dropped at the shore row"
    assert plan.moves[-1].src == (0, 89)  # the final move steps off WaterPath at Row 89

    # The lower two seams must still resolve to their own offsets (no regression/#501).
    green = _option(targets, "edge:W:3:59")
    assert green.at == (0, 0)
    assert plan_target(nav, nav.search(), green).moves[-1].src == (0, 0)
    six = _option(targets, "edge:W:3:18")
    assert six.at == (0, 40)
    assert plan_target(nav, nav.search(), six).moves[-1].src == (0, 40)
