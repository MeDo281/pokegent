"""Regression (live Ruby Path B3F, #496): a respawning pocket boulder must not block the plan.

Live Ruby Path B3F (live-0445): the player arrives in a pocket sealed by boulder A. The way out
is pushing A aside; the way on is nine pushes of a corridor boulder B far to the east. The exit
search pruned every push made after A was displaced and far from the player (A would respawn on
its template tile, which does not matter once the player has left the pocket), and capped plans at
eight pushes, so every ``boulder_plan:*`` was ``unsolvable`` and the player had only the ladder.

Only invented map data: no ROM layout, save, capture or generated game data is read.
"""

from pokegent.actions.field.boulder_options import BoulderPlans
from pokegent.actions.field.boulders import Goal, Plan
from pokegent.games.gen3.firered.maps.map_behaviors import MB
from pokegent.games.gen3.firered.maps.map_schema import (
    LiveObject,
    MapGrid,
    MapIdentity,
    MapLayoutInfo,
    MapObject,
    MapState,
    PlayerPlacement,
    WarpInfo,
)

W, H = 40, 12
FLOOR = 1
Y = 2
# A can be pushed east once to x=4 and passed through the nook under x=3..6 (row Y+1).
# B starts at x=19 and is pushed east to x=28 (nine pushes) where a nook under x=27..29 lets the
# player pass it to the exit at x=30.
FLOORS = (
    {(x, Y) for x in range(1, 31)}
    | {(x, Y + 1) for x in range(3, 7)}
    | {(x, Y + 1) for x in range(27, 30)}
)
EXIT = (30, Y)


def _boulder(local_id, x, y):
    live = LiveObject(
        slot=local_id, local_id=local_id, x=x, y=y, prev_x=x, prev_y=y, initial_x=x, initial_y=y,
        facing=None, elevation=3, invisible=False, off_screen=False, moving=False, range_x=0,
        range_y=0, map_group=1, map_number=1, graphics_id=97, movement_type=0,
    )  # fmt: skip
    return MapObject(
        local_id=local_id, graphics_id=97, role="boulder", x=x, y=y, elevation=3, movement_type=0,
        movement_type_name="none", range_x=0, range_y=0, trainer_type=0, trainer_range=0,
        script_ptr=None, hidden_flag_id=0, hidden_flag_set=None, source="template+live",
        live=live, blocks_tile=True,
    )  # fmt: skip


def _state():
    blocks = [0x3FF] * ((W + 14) * (H + 14))
    for y in range(H):
        for x in range(W):
            blocks[(y + 7) * (W + 14) + x + 7] = (
                (FLOOR | (3 << 12)) if (x, y) in FLOORS else (FLOOR | (1 << 10) | (3 << 12))
            )
    px, py = 2, Y
    return MapState(
        identity=MapIdentity(
            group=1,
            number=1,
            name="InventedPocketRespawn",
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
            attributes=((FLOOR, MB["MB_NORMAL"]),),
        ),  # fmt: skip
        player=PlayerPlacement(
            save_x=px,
            save_y=py,
            avatar_x=px,
            avatar_y=py,
            prev_x=px,
            prev_y=py,
            x=px,
            y=py,
            position_consistent=True,
            facing="W",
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
        objects=(_boulder(1, 3, Y), _boulder(2, 19, Y)),
        warps=(
            WarpInfo(
                index=0,
                x=EXIT[0],
                y=EXIT[1],
                elevation=3,
                dest_group=1,
                dest_number=2,
                dest_name="InventedNext",
                dest_warp_id=0,
                dynamic=False,
                tile_behavior=MB["MB_NORMAL"],
                tile_kind="cave_door",
                trigger="step",
                trigger_direction=None,
            ),
        ),
        strength_active=True,
    )


def test_exit_behind_a_pocket_boulder_and_a_nine_push_corridor_is_planned():
    state = _state()
    plans = BoulderPlans()
    result = plans.plans(state, plans.world(state), (Goal("warp", (0,)),))[Goal("warp", (0,))]
    assert isinstance(result, Plan), result
    assert len(result.pushes) >= 10
    assert [p.boulder for p in result.pushes][0] == 1  # the pocket boulder first
