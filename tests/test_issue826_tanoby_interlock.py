"""Issue #826: Tanoby corner switches reported unsolvable for interlocked boulders.

Live report (Tanoby chamber, 20.12.): two boulders at (7,10)+(8,10) interlock —
each sits on the other's east/west stand tile — and the corner switches 4:4 / 10:4
were never offered (planner reason ``unsolvable``). This test reproduces the same
geometry synthetically (invented map data, no ROM) and pins whether the bounded A*
solver can still separate the pair and reach a corner switch.

The point of the repro is to distinguish:
  A) solver gap  -- the plan EXISTS but the search returns NoPlan(unsolvable);
  B) true unsolvable -- the boulders really cannot reach the switch in this layout
     (then the fix belongs to bounded optional-goal recovery, the issue's second half).
"""

from pokegent.actions.field.boulders import BoulderWorld, Goal, NoPlan, Plan
from pokegent.games.gen3.firered.maps.map_behaviors import MB
from pokegent.games.gen3.firered.maps.map_schema import (
    LiveObject,
    MapGrid,
    MapIdentity,
    MapLayoutInfo,
    MapObject,
    MapState,
    PlayerPlacement,
)

W = H = 16
FLOOR, BUTTON = 1, 2
TILES = {FLOOR: MB["MB_NORMAL"], BUTTON: MB["MB_STRENGTH_BUTTON"]}


def _object(local_id, x, y, role="boulder"):
    live = LiveObject(
        slot=local_id, local_id=local_id, x=x, y=y, prev_x=x, prev_y=y, initial_x=x,
        initial_y=y, facing=None, elevation=3, invisible=False, off_screen=False,
        moving=False, range_x=0, range_y=0, map_group=91, map_number=7, graphics_id=97,
        movement_type=0,
    )  # fmt: skip
    return MapObject(
        local_id=local_id, graphics_id=97, role=role, x=x, y=y, elevation=3,
        movement_type=0, movement_type_name="none", range_x=0, range_y=0, trainer_type=0,
        trainer_range=0, script_ptr=None, hidden_flag_id=0, hidden_flag_set=None,
        source="template+live", live=live, blocks_tile=True,
    )  # fmt: skip


def _room(*, bottom_wall=False, player=(5, 12)):
    """10x10 floor room (x 3..12) with the two interlocked boulders and the two corner
    switches. ``bottom_wall`` shrinks the walkable rows to y 3..11 (wall at y=12) and
    places the boulders on the bottom row y=11: each boulder's north stand / south
    landing tile is the wall, and east/west stands are the other boulder's tile."""
    blocks = [0x3FF] * ((W + 14) * (H + 14))

    def put(x, y, metatile, collision=0):
        blocks[(y + 7) * (W + 14) + x + 7] = metatile | (collision << 10) | (3 << 12)

    for y in range(H):
        for x in range(W):
            put(x, y, FLOOR)
    # room walls: columns x=2 / x=13, rows y=2 and the bottom row (kept open otherwise)
    for y in range(H):
        put(2, y, FLOOR, collision=1)
        put(13, y, FLOOR, collision=1)
    for x in range(W):
        put(x, 2, FLOOR, collision=1)
        put(x, 12 if bottom_wall else 13, FLOOR, collision=1)
    # corner switches (matches live coords 4:4 / 10:4): a boulder resting there pins.
    put(4, 4, BUTTON)
    put(10, 4, BUTTON)
    boulders = ((7, 11), (8, 11)) if bottom_wall else ((7, 10), (8, 10))
    return MapState(
        identity=MapIdentity(
            group=91,
            number=7,
            name="TanobyInterlockRepro",
            layout_id=1,
            region_section_id=0,
            map_type=0,
            map_type_name="cave",
            weather=0,
            cave=0,
            floor_num=0,
            battle_type=0,
            music=0,
            biking_allowed=False,
            allow_escaping=False,
            allow_running=True,
            identity_verified=True,
        ),  # fmt: skip
        layout=MapLayoutInfo(
            width=W,
            height=H,
            border_width=1,
            border_height=1,
            border=(0,),
            primary_tileset=0,
            secondary_tileset=0,
            layout_ptr=0,
        ),  # fmt: skip
        grid=MapGrid(
            columns=W + 14,
            rows=H + 14,
            blocks=tuple(blocks),
            attributes=tuple(TILES.items()),
        ),  # fmt: skip
        player=PlayerPlacement(
            save_x=player[0],
            save_y=player[1],
            avatar_x=player[0],
            avatar_y=player[1],
            prev_x=player[0],
            prev_y=player[1],
            x=player[0],
            y=player[1],
            position_consistent=True,
            facing="N",
            elevation=3,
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
        ),  # fmt: skip
        objects=(_object(1, *boulders[0]), _object(2, *boulders[1])),
        strength_active=True,
    )


def _solve(state, goal_tile):
    world = BoulderWorld.from_state(state)
    return world.solve(Goal("switch", goal_tile))


def test_interlocked_boulders_reach_corner_switch_when_not_pinned():
    """Variant A: the pair is on a free floor row; a real push sequence must exist.
    A NoPlan(unsolvable) here is a solver gap (issue #826's first half)."""
    state = _room(bottom_wall=False)
    for tile in ((4, 4), (10, 4)):
        result = _solve(state, tile)
        assert isinstance(result, Plan), (
            f"corner switch {tile} must be solvable; solver returned {result!r}"
        )
        assert result.pushes, "an empty plan is not a solution"


def test_interlocked_pair_against_wall_is_genuinely_unsolvable():
    """Variant B: with a wall immediately below row 10 neither boulder has any legal
    push (each blocks the other's east/west stand; no stand tile to the south). The
    verdict must be a typed NoPlan -- and recovery, not force, is the correct answer."""
    state = _room(bottom_wall=True)
    for tile in ((4, 4), (10, 4)):
        result = _solve(state, tile)
        assert isinstance(result, NoPlan), (
            f"wall-pinned corner {tile} must be unsolvable; solver returned {result!r}"
        )
        assert result.reason in ("unsolvable", "bound"), result.reason
