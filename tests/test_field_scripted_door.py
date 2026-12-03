"""Scripted (password) door: a warp to an indoor map that is not a warp metatile.

Five Island Meadow's Rocket Warehouse entrance is a real door that FireRed opens
with a script (a password prompt; two passwords).  The map carries a warp row to
``FiveIsland_RocketWarehouse`` but the tile's metatile behavior is ``normal``, so
``warp_target`` drops it as ``unavailable="not_warp_metatile"`` and the engine only
ever surfaces the collocated door-opening background "sign" as an ambiguous
"scripted interaction" -- the player stands against the door with no way in.

The fix: a warp with ``trigger is None`` that has a collocated scripted-door
background sign (a bg "sign" event on the warp tile) is a scripted door and must be
offered as a real ``door`` entry (stand south, press north), not dropped.
"""

from pokegent.actions.field.targets import warp_target
from pokegent.games.gen3.firered.maps.map_schema import (
    BgEventInfo,
    MapGrid,
    MapIdentity,
    MapLayoutInfo,
    MapState,
    PlayerPlacement,
    WarpInfo,
)


def _identity() -> MapIdentity:
    return MapIdentity(
        group=3,
        number=56,
        name="FiveIsland_Meadow",
        layout_id=248,
        region_section_id=0,
        map_type=3,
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


def _layout() -> MapLayoutInfo:
    return MapLayoutInfo(
        width=24,
        height=40,
        border_width=7,
        border_height=7,
        border=(0,) * (7 * 7),
        primary_tileset=0,
        secondary_tileset=0,
        layout_ptr=0,
    )


def _player() -> PlayerPlacement:
    return PlayerPlacement(
        save_x=12,
        save_y=22,
        avatar_x=12,
        avatar_y=22,
        prev_x=12,
        prev_y=22,
        x=12,
        y=22,
        position_consistent=True,
        facing="N",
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


def _state(warps=(), bgs=()) -> MapState:
    cols, rows = 24 + 14, 40 + 14  # map + 7-tile border on each side
    blocks = [0x3FF] * (cols * rows)
    for y in range(40):
        for x in range(24):
            blocks[(y + 7) * cols + x + 7] = 0
    return MapState(
        identity=_identity(),
        layout=_layout(),
        grid=MapGrid(columns=cols, rows=rows, blocks=tuple(blocks), attributes=((0, 0),)),
        player=_player(),
        warps=tuple(warps),
        bg_events=tuple(bgs),
        objects=(),
    )


def _warehouse_door_warp() -> WarpInfo:
    # Exactly what the ROM reports for Five Island Meadow: a warp row to the Rocket
    # Warehouse whose tile is NOT a warp metatile (tile_behavior 0 = normal).  This is
    # the shape that today falls into warp_target's "not_warp_metatile" drop.
    return WarpInfo(
        index=0,
        x=12,
        y=21,
        elevation=0,
        dest_group=1,
        dest_number=114,
        dest_name="FiveIsland_RocketWarehouse",
        dest_warp_id=0,
        dynamic=False,
        tile_behavior=0,  # "normal", not a warp door metatile
        tile_kind="normal",
        trigger=None,
        trigger_direction=None,
        knowledge="observed",
    )


def _door_sign() -> BgEventInfo:
    # The collocated door-opening script (lockall / password prompt / setmetatile),
    # reported by the ROM as a "sign" kind background event on the warp tile.
    return BgEventInfo(
        index=0,
        x=12,
        y=21,
        elevation=0,
        kind_id=0,
        kind="sign",
        sign_facing=None,
        hidden_item=None,
        script_ptr=0x816A6A2,
        knowledge="observed",
    )


def test_scripted_door_warp_is_offered_as_door_entry():
    """The non-warp-metatile warp backed by a collocated door sign must surface as a door."""
    state = _state(warps=(_warehouse_door_warp(),), bgs=(_door_sign(),))
    target = warp_target(state, None, state.warps[0])  # type: ignore[arg-type]
    assert target.final == "door", f"expected a door entry, got final={target.final!r}"
    assert target.kind == "warp"
    assert target.unsupported is None and target.unavailable is None, (
        f"scripted door must not be marked unusable: "
        f"unsupported={target.unsupported!r} unavailable={target.unavailable!r}"
    )
    # stand south of the door, face north, press forward (the A press runs the script)
    assert target.approaches and target.approaches[0].stand == (12, 22)
    assert target.approaches[0].face == "N"
    assert target.press == "N"
    assert target.label  # a real "go through the door" style label


def test_same_warp_without_collocated_door_sign_stays_a_diagnostic():
    """A normal-metatile warp NOT backed by a scripted-door sign is still dropped.

    The fix must be narrowly scoped: only a collocated scripted door turns the
    row into an entry.  A plain non-warp row with every other fact identical must
    keep today's ``unavailable="not_warp_metatile"`` diagnostic so real step warps
    (ladders, cave doors, escalators) never silently gain a bogus "door" entry.
    """
    state = _state(warps=(_warehouse_door_warp(),), bgs=())
    target = warp_target(state, None, state.warps[0])  # type: ignore[arg-type]
    assert target.final == "step"
    assert target.unavailable == "not_warp_metatile", target.unavailable
    assert target.unsupported is None
