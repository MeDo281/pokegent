"""Collect-source NPC gift surfacing for the Mt Ember Ruby Path B5F gem-giver.

Live Ruby is item 373 gifted by NPC local_id=1 at tile (7,7) on map (1,102).

A floor NPC gift can be a ROM-proven claimable collect source for the current
collect objective (item 373) even while its hide flag is set in RAM -- the
collect resolver keeps its stand tile because spawned_by is None (it is not a
spawner refill; 83feeda).  Before this fix object_targets() refused any NPC with
hidden_flag_set True, so the gem-giver never surfaced a ``talk:1`` option and
the Ruby could not be claimed.

The fix threads an explicit ``claimable_collect_npcs`` proof from the builder
(which has collect_sources knowledge) into object_targets/enumerate_targets.  It
must surface the talk option for exactly those validated collect NPCs while
leaving the generic set-hidden refusal untouched for fight/unknown targets.
"""
import pokegent.actions.field.nav as N
from pokegent.actions.field.macros import _find
from pokegent.actions.field.targets import object_targets
from pokegent.games.gen3.firered.maps.map_schema import (
    MapGrid,
    MapIdentity,
    MapLayoutInfo,
    MapObject,
    MapState,
    PlayerPlacement,
)


def _nav(_state: MapState) -> N.Navigator:
    class _StubNav:
        def interaction_approaches(self, tile, *, face_only=None, counter_ok=True):
            x, y = tile
            return [((x - 1, y), "E"), ((x + 1, y), "W")]

    return _StubNav()  # type: ignore[return-value]


def _state(objects: tuple[MapObject, ...]) -> MapState:
    identity = MapIdentity(
        group=1,
        number=102,
        name="Mt Ember, Ruby Path B5F",
        layout_id=1,
        region_section_id=0,
        map_type=0,
        map_type_name="indoor",
        weather=0,
        cave=0,
        floor_num=0,
        battle_type=0,
        music=0,
        biking_allowed=False,
        allow_escaping=False,
        allow_running=True,
        identity_verified=True,
    )
    layout = MapLayoutInfo(
        width=5,
        height=5,
        border_width=1,
        border_height=1,
        border=(0,),
        primary_tileset=0,
        secondary_tileset=0,
        layout_ptr=0,
    )
    player = PlayerPlacement(
        save_x=2,
        save_y=2,
        avatar_x=2,
        avatar_y=2,
        prev_x=2,
        prev_y=2,
        x=2,
        y=2,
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
    blocks = [0x3FF] * (19 * 19)
    for y in range(5):
        for x in range(5):
            blocks[(y + 7) * 19 + x + 7] = 0
    return MapState(
        identity=identity,
        layout=layout,
        grid=MapGrid(columns=19, rows=19, blocks=tuple(blocks), attributes=((0, 0),)),
        player=player,
        objects=objects,
    )


def _gem_giver(
    *,
    local_id: int = 1,
    x: int = 7,
    y: int = 7,
    hidden_flag_set: bool | None = True,
) -> MapObject:
    return MapObject(
        local_id=local_id,
        graphics_id=1,
        template_graphics_id=1,
        role="npc",
        x=x,
        y=y,
        elevation=0,
        movement_type=0,
        movement_type_name="none",
        range_x=0,
        range_y=0,
        trainer_type=0,
        trainer_range=0,
        script_ptr=0x100,
        hidden_flag_id=0x30,
        hidden_flag_set=hidden_flag_set,
        source="template",
        live=None,
        blocks_tile=True,
    )


def test_locked_claimable_collect_npc_surfaces_talk_when_proven():
    npc = _gem_giver()  # hide flag SET -> source status "locked", spawned_by None
    state = _state((npc,))
    # Before the fix this emitted no talk:1 (the gem-giver was dropped by the
    # generic set-hidden refusal).  After the fix the builder-proven set marks it
    # claimable for the collect objective, so the talk option must surface.
    targets = object_targets(
        state,
        _nav(state),
        required_npc=1,
        exempt_required_npc_hidden=True,
        claimable_collect_npcs=frozenset({1}),
    )
    ids = [t.option_id for t in targets]
    assert "talk:1" in ids
    info = next(t.info for t in targets if t.option_id == "talk:1")
    assert info["objective_target"] is True


def test_locked_collect_npc_still_refused_without_proof():
    npc = _gem_giver()
    state = _state((npc,))
    # Without the collect proof (claimable_collect_npcs empty) the set-hidden
    # refusal must remain: a fight/unknown required NPC is never invented.
    targets = object_targets(
        state, _nav(state), required_npc=1, exempt_required_npc_hidden=True
    )
    assert all(t.option_id != "talk:1" for t in targets)


def test_collect_npc_blanket_refusal_not_loosened_for_non_objective():
    npc = _gem_giver()
    state = _state((npc,))
    # An unrelated locked NPC is not surfaced just because some collect source is
    # claimable -- the proof must name this exact local_id.
    targets = object_targets(
        state,
        _nav(state),
        required_npc=None,
        exempt_required_npc_hidden=True,
        claimable_collect_npcs=frozenset({1}),
    )
    assert all(t.option_id != "talk:1" for t in targets)
    other = _gem_giver(local_id=8)
    other_state = _state((other,))
    other_targets = object_targets(
        other_state,
        _nav(other_state),
        required_npc=8,
        exempt_required_npc_hidden=True,
        claimable_collect_npcs=frozenset({1}),  # proves 1, not 8
    )
    assert all(t.option_id != "talk:8" for t in other_targets)


def test_executor_refind_resolves_hidden_collect_npc_only_when_proof_carried():
    """The talk option surfaces at build time, but the executor re-resolves it at run
    time via macros._find().  If the proof is not carried onto the option the hidden
    gem-giver is dropped again (target_gone, inputs:0, E_POSTCONDITION_NOT_MET).
    """
    npc = _gem_giver()
    state = _state((npc,))
    nav = N.Navigator(state)

    # RED -- live failure reproduced: without the claimable proof the executor cannot
    # find the hidden (RAM flag set) gem-giver, exactly the live-0544 inputs:0 failure.
    assert _find(state, nav, "talk:1") is None

    # GREEN -- once the builder threads the proven set onto the option facts, the
    # executor re-resolves the same target and interaction can start.
    target = _find(state, nav, "talk:1", claimable_collect_npcs=frozenset({1}))
    assert target is not None
    assert target.option_id == "talk:1"

    # The generic refusal stays for any NPC not named by the proof.
    other = _gem_giver(local_id=8)
    other_state = _state((other,))
    assert _find(other_state, N.Navigator(other_state), "talk:8",
                 claimable_collect_npcs=frozenset({1})) is None


def test_executor_refind_carries_full_claimable_set_for_proven_option():
    npc = _gem_giver(local_id=1)
    state = _state((npc,))
    nav = N.Navigator(state)
    # The option facts carry the whole proven set (macros._claimable_from reads it).
    target = _find(state, nav, "talk:1", claimable_collect_npcs=frozenset({1}))
    assert target is not None and target.option_id == "talk:1"


def test_item_ball_key_item_pickup_carries_approach_coordinates() -> None:
    source = _source(kind="item_ball", x=29, y=11)
    target = _resolve("collect", ResolvedTarget(item=RUBY),
                      collect_sources=lambda snapshot, item: (source,))
    assert target is not None
    assert (target.x, target.y) == (source.x, source.y)


# Live Ruby is item 373 gifted by NPC local_id=1 at tile (7,7) on map (1,102).
LIVE_ITEM = 373
LIVE_MAP = (1, 102)
LIVE_NPC = 1
LIVE_TILE = (7, 7)


def test_map_scoped_collect_surfaces_npc_gift_on_that_map() -> None:
    """A collect objective whose target names only a map (group/number, no x/y/npc)
    must still resolve the ``npc`` gift source on that map. Prior to the fix the
    ``map_key is None`` gate in ``is_collect_item`` dropped map-scoped collect
    objectives entirely, so the sealed floor offered no walk-to-NPC or talk option
    (the live Ruby B5F blocker). ``map_key`` is a read-only property of group/number,
    so a map-scoped target is expressed via those two fields."""
    sx, sy = LIVE_TILE
    source = CollectSource(LIVE_MAP, "Mt Ember Ruby Path B5F", LIVE_NPC, "npc",
                           sx, sy, LIVE_ITEM, 0x30, "available")
    target = _resolve("collect", ResolvedTarget(group=1, number=102, item=LIVE_ITEM),
                      collect_sources=lambda snapshot, it: (source,))
    assert target is not None
    assert (target.map_key, target.npc, target.item) == (LIVE_MAP, LIVE_NPC, LIVE_ITEM)
    assert (target.x, target.y) == (sx, sy)


def test_map_scoped_collect_with_source_elsewhere_leaves_target_unchanged() -> None:
    # If the target names a map but no source for this item lives on it (source is
    # elsewhere in the ROM), do not emit a misleading "no source" navigation reason.
    source = _source()  # on (1,137), not the named map
    target = _resolve("collect", ResolvedTarget(group=9, number=9, item=RUBY),
                      collect_sources=lambda snapshot, it: (source,))
    assert target is None
