"""Ruin Valley Dotted Hole door: Cut on the braille tile (24,25) facing north.

pret facts (src/fldeff_cut.c, ``CutMoveRuinValleyCheck``): Cut opens the door only when
``FLAG_USED_CUT_ON_RUIN_VALLEY_BRAILLE`` (0x2E3) is clear, the player is on
``SIX_ISLAND_RUIN_VALLEY`` (map group 3, number 61) at (24, 25) and faces north.  The
party menu owns the field move, so the option walks to the tile, faces north and then
uses Cut through the existing party-menu macro.
"""

from types import SimpleNamespace

from test_probe_primitives import snapshot

from pokegent.actions.field import macros, verify
from pokegent.actions.field.builder import FieldBuilder
from pokegent.games.gen3 import mechanics_constants as K
from pokegent.games.gen3 import mechanics_ids as I
from pokegent.games.gen3.firered.maps.map_schema import (
    MapGrid,
    MapIdentity,
    MapLayoutInfo,
    MapObject,
    MapState,
    PlayerPlacement,
    WarpInfo,
)
from pokegent.games.gen3.firered.reader.schemas import FlagSet
from pokegent.options.registry import BuildContext
from pokegent.state.scenes import SceneResult

RUIN_VALLEY = (3, 61)
BRAILLE_TILE = (24, 25)
FLAG_USED_CUT_ON_RUIN_VALLEY_BRAILLE = 0x2E3
OPTION_ID = "cut_door:3:61"


def _state(
    *,
    map_key: tuple[int, int] = RUIN_VALLEY,
    name: str = "SixIsland_RuinValley",
    objects: tuple[MapObject, ...] = (),
) -> MapState:
    width = height = 40
    columns = rows = width + 14  # 7-tile ring on each side, as the game's backup grid
    identity = MapIdentity(
        group=map_key[0],
        number=map_key[1],
        name=name,
        layout_id=1,
        region_section_id=0,
        map_type=0,
        map_type_name="outdoor",
        weather=0,
        cave=0,
        floor_num=0,
        battle_type=0,
        music=0,
        biking_allowed=True,
        allow_escaping=False,
        allow_running=True,
        identity_verified=True,
    )
    layout = MapLayoutInfo(
        width=width,
        height=height,
        border_width=1,
        border_height=1,
        border=(0,),
        primary_tileset=0,
        secondary_tileset=0,
        layout_ptr=0,
    )
    player = PlayerPlacement(
        save_x=20,
        save_y=30,
        avatar_x=20,
        avatar_y=30,
        prev_x=20,
        prev_y=30,
        x=20,
        y=30,
        position_consistent=True,
        facing="S",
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
    door = WarpInfo(
        index=0,
        x=24,
        y=24,
        elevation=0,
        dest_group=3,
        dest_number=67,
        dest_name="SixIsland_DottedHole_1F",
        dest_warp_id=0,
        dynamic=False,
        tile_behavior=None,
        tile_kind="door",
        trigger="door",
        trigger_direction=None,
    )
    return MapState(
        identity=identity,
        layout=layout,
        grid=MapGrid(
            columns=columns,
            rows=rows,
            blocks=tuple([0] * (columns * rows)),
            attributes=((0, 0),),
        ),
        player=player,
        warps=(door,),
        objects=objects,
    )


def _blocker() -> MapObject:
    return MapObject(
        local_id=1,
        graphics_id=1,
        template_graphics_id=1,
        role="npc",
        x=BRAILLE_TILE[0],
        y=BRAILLE_TILE[1],
        elevation=0,
        movement_type=0,
        movement_type_name="face_up",
        range_x=0,
        range_y=0,
        trainer_type=0,
        trainer_range=0,
        script_ptr=0x100,
        hidden_flag_id=0,
        hidden_flag_set=None,
        source="template",
        live=None,
        blocks_tile=True,
    )


def _snapshot(
    *,
    state: MapState | None = None,
    flags: tuple[int, ...] = (),
    carrier: bool = True,
    badges: tuple[int, ...] = (K.BADGE_CASCADE,),
    flags_readable: bool = True,
):
    base = snapshot()
    party = (
        (
            SimpleNamespace(
                slot=0,
                species=6,
                moves=(SimpleNamespace(move_id=I.MOVE_CUT, pp=15),),
            ),
        )
        if carrier
        else ()
    )
    return base.model_copy(
        update={
            "map": state or _state(),
            "party": party,
            "player": base.player.model_copy(update={"badges": badges}),
            "flags": FlagSet(set_ids=tuple(sorted(flags))) if flags_readable else None,
        }
    )


def _options(snap) -> tuple:
    draft = FieldBuilder(field_menu=False).build(
        BuildContext(
            snapshot=snap,
            scene=SceneResult(scene_id="field.free", confidence=1, detector="synthetic"),
        )
    )
    return draft.options


def _cut_door(snap):
    return [option for option in _options(snap) if option.id == OPTION_ID]


def test_offered_with_cut_usable_flag_clear_and_on_the_map():
    doors = _cut_door(_snapshot())

    assert len(doors) == 1
    option = doors[0]
    assert option.chooseable
    assert option.executor_ref == "field.use_cut_door"
    assert dict(option.executor_args) == {
        "x": BRAILLE_TILE[0],
        "y": BRAILLE_TILE[1],
        "direction": "N",
        "party_slot": 0,
        "move_id": I.MOVE_CUT,
    }
    assert option.postcondition_ref == "field.cut_door_done"
    target = option.facts["target"]
    assert target["kind"] == "tile"
    assert tuple(target["at"]) == BRAILLE_TILE
    assert target["facing"] == "N"
    assert option.facts["field_move"] == "cut"


def test_absent_on_another_map():
    other = _state(map_key=(3, 60), name="SixIsland_RuinValley_Other")
    assert _cut_door(_snapshot(state=other)) == []


def test_absent_when_the_flag_is_already_set():
    snap = _snapshot(flags=(FLAG_USED_CUT_ON_RUIN_VALLEY_BRAILLE,))
    assert _cut_door(snap) == []


def test_absent_when_flags_are_unreadable():
    assert _cut_door(_snapshot(flags_readable=False)) == []


def test_absent_without_a_cut_carrier():
    assert _cut_door(_snapshot(carrier=False)) == []


def test_absent_without_the_cascade_badge():
    assert _cut_door(_snapshot(badges=())) == []


def test_absent_when_the_braille_tile_is_not_reachable():
    blocked = _state(objects=(_blocker(),))
    assert _cut_door(_snapshot(state=blocked)) == []


def test_executor_and_verifier_are_registered():
    refs = {spec.ref for spec in macros.executor_specs()}
    assert "field.use_cut_door" in refs
    specs = {spec.ref: spec for spec in verify.verifier_specs()}
    assert "field.cut_door_done" in specs


def test_verifier_waits_for_the_door_flag():
    spec = {s.ref: s for s in verify.verifier_specs()}["field.cut_door_done"]
    clear = SimpleNamespace(after=_snapshot())
    opened = SimpleNamespace(after=_snapshot(flags=(FLAG_USED_CUT_ON_RUIN_VALLEY_BRAILLE,)))
    unreadable = SimpleNamespace(after=_snapshot(flags_readable=False))

    assert spec.predicate(clear) is False
    assert spec.predicate(unreadable) is False
    assert spec.predicate(opened) is True
