"""A status='locked', spawner-less collect source is a SCRIPTED pedestal/tile claim, not an
adjacent-NPC talk.

The Mt Ember Ruby Path B5F ruby (item 373) is issued by an object (local_id 1 @ (7,7)) whose
hide flag 138 is SET, so it is genuinely absent from the live object list in-game. Prior fixes
(3b26b46e / 23baac2 / f43c74d) forced a single A-press ``talk:1`` through the engine's hidden-flag
gate, but the game still refuses to fire a dialogue against a hidden object, so the press changes
nothing. The POSTFIX deficit is in the planner: ``resolve_collect_navigation`` routed a locked,
spawned_by-None collect source as an adjacent-NPC talk (npc=object_id) instead of a
scripted-trigger/tile collect target.

This fix stops the planner from routing a locked/spawner-less hidden source as an adjacent talk and
makes it produce a scripted-trigger/tile-style collect target whose stand is the gem trigger tile.
"""
from types import SimpleNamespace

import pokegent.actions.field.nav as N
from pokegent.actions.field.targets import object_targets
from pokegent.games.gen3.firered.maps.world import CollectSource
from pokegent.goals.models import Objective
from pokegent.goals.validate import ResolvedObjective, ResolvedTarget
from pokegent.navigation.objectives import resolve_collect_navigation

B5F = (1, 102)
RUBY = 373
HIDE_FLAG = 0x30  # 138 -> hide flag -> source.status == "locked"


def _nav(_state: object) -> N.Navigator:
    class _StubNav:
        def interaction_approaches(self, tile, *, face_only=None, counter_ok=True):
            x, y = tile
            return [((x - 1, y), "E"), ((x + 1, y), "W")]

    return _StubNav()  # type: ignore[return-value]


def _snapshot() -> SimpleNamespace:
    # resolve_collect_navigation only touches snapshot.map for the species/static paths, none
    # of which fire for an item collect, so a bare stub is faithful here.
    return SimpleNamespace(foo=None)


def _gem_source() -> CollectSource:
    # object local_id 1 @ (7,7), role npc, hide flag SET -> status "locked", spawned_by None.
    return CollectSource(
        B5F, "Mt Ember, Ruby Path B5F", 1, "npc", 7, 7, RUBY, HIDE_FLAG, "locked",
        spawned_by=None,
    )


def _resolve(source: CollectSource) -> ResolvedObjective | None:
    current = ResolvedObjective(
        Objective(objective_id="ruby", revision=1, kind="collect"),
        ResolvedTarget(item=RUBY, group=B5F[0], number=B5F[1]),
        (),
    )
    world = SimpleNamespace(collect_sources=lambda snapshot, item: (source,))
    resolved, sources = resolve_collect_navigation(_snapshot(), current, world)
    assert len(sources) == 1  # the locked source is the only ROM source
    return resolved


def test_locked_spawner_less_collect_is_scripted_tile_not_adjacent_talk():
    resolved = _resolve(_gem_source())
    assert resolved is not None
    target = resolved.navigation_target
    # The source is the gem object; before the fix the planner routed it as an adjacent
    # "talk to person 1" (npc=1). It must NOT be an adjacent-NPC talk against a hidden object.
    assert target is not None
    assert target.item == RUBY
    assert target.map_key == B5F
    assert target.npc is None  # RED now fails: today npc == 1 (adjacent talk)
    assert (target.x, target.y) == (7, 7)  # the scripted trigger stand is the gem tile


def test_locked_spawner_less_source_does_not_certify_talk_option():
    resolved = _resolve(_gem_source())
    assert resolved is not None
    target = resolved.navigation_target
    # A hidden source must never surface a "Talk to a person" talk:1 final action. The
    # claiming proof (claimable_collect_npcs={1}) alone must not certify talk against a
    # still-hidden object when the planner did not route an adjacent-npc target.
    required_npc = None if target is None else target.npc  # planner no longer names object 1
    # object_targets needs a real MapState; build one the same way the surfacing examplar does.
    from pokegent.games.gen3.firered.maps.map_schema import (
        MapGrid,
        MapIdentity,
        MapLayoutInfo,
        MapObject,
        MapState,
        PlayerPlacement,
    )

    def _obj(local_id: int, x: int, y: int, hidden: bool | None = True) -> MapObject:
        return MapObject(
            local_id=local_id, graphics_id=1, template_graphics_id=1, role="npc",
            x=x, y=y, elevation=0, movement_type=0, movement_type_name="none",
            range_x=0, range_y=0, trainer_type=0, trainer_range=0, script_ptr=0x100,
            hidden_flag_id=HIDE_FLAG, hidden_flag_set=hidden, source="template",
            live=None, blocks_tile=True,
        )

    state = MapState(
        identity=MapIdentity(
            group=B5F[0], number=B5F[1], name="Mt Ember, Ruby Path B5F", layout_id=1,
            region_section_id=0, map_type=0, map_type_name="indoor", weather=0, cave=0,
            floor_num=0, battle_type=0, music=0, biking_allowed=False, allow_escaping=False,
            allow_running=True, identity_verified=True,
        ),
        layout=MapLayoutInfo(
            width=19, height=19, border_width=1, border_height=1, border=(0,),
            primary_tileset=0, secondary_tileset=0, layout_ptr=0,
        ),
        grid=MapGrid(
            columns=19, rows=19,
            blocks=tuple([0x3FF] * (19 * 19)),
            attributes=((0, 0),),
        ),
        player=PlayerPlacement(
            save_x=8, save_y=7, avatar_x=8, avatar_y=7, prev_x=8, prev_y=7, x=8, y=7,
            position_consistent=True, facing="W", elevation=0, object_event_id=0,
            avatar_flags=0, surfing=False, underwater=False, biking=False,
            controllable_flag=True, forced=False, moving=False, tile_transition_state=0,
            running_state=0,
        ),
        objects=(_obj(1, 7, 7),),
    )
    targets = object_targets(
        state,
        _nav(state),
        required_npc=required_npc,
        exempt_required_npc_hidden=True,
        claimable_collect_npcs=frozenset({1}),
    )
    assert all(t.option_id != "talk:1" for t in targets)
