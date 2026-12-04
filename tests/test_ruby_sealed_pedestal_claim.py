"""The B5F pedestal collect: a claimable hidden gem-giver must surface an in-place claim.

Live Mt Ember Ruby Path B5F (2026-12-04): item 373 is gifted by an object (local_id 1 at the
Ruby pedestal tile) whose hide flag is set (status=locked, spawned_by=None), so it is absent
from the live object list and ``object_targets`` can never produce a ``talk`` for it.  After
the sealed-floor walk-fallback (hotfix #533) moved the player onto the gem trigger tile (7,3),
the frame offered only warp/walk/sign tiles -- NO way to claim the Ruby.  This regression
asserts that a ROM-proven claimable hidden gem-giver on the player's own tile emits a
zero-step in-place ``field.claim_collect`` option (PRESS A on the pedestal), gated on the
``claimable_collect_npcs`` proof set and on the player already standing on the trigger tile.
"""
from types import SimpleNamespace

from test_field_targets_hidden_flags import _object, _state
from test_probe_primitives import snapshot

from pokegent.actions.field.builder import FieldBuilder
from pokegent.games.gen3.firered.maps.world import CollectSource
from pokegent.goals.models import Objective
from pokegent.goals.validate import ResolvedObjective, ResolvedTarget
from pokegent.options.registry import BuildContext
from pokegent.state.scenes import SceneResult

B5F = (1, 102)
RUBY = 373
LOCAL_ID = 1
ROM_XY = (7, 7)   # the object 1 gem-giver's recorded ROM position (hide flag 138 SET)
TILE = (7, 3)     # the reachable pedestal / gem trigger tile the player stands on to press A


def _gem_source(xy: tuple[int, int] = ROM_XY) -> CollectSource:
    return CollectSource(B5F, "Mt Ember, Ruby Path B5F", LOCAL_ID, "npc",
                         xy[0], xy[1], RUBY, 0x30, "locked", spawned_by=None)


def _builder(player_xy: tuple[int, int], nested: bool = True,
             source_map: tuple[int, int] = B5F):
    """FieldBuilder whose collect objective targets the Ruby on B5F and whose ROM index proves
    the hidden gem-giver claimable on this map."""
    def objectives(_goal):
        return ResolvedObjective(
            Objective(objective_id="collect_ruby", revision=1, kind="collect"),
            ResolvedTarget(group=source_map[0], number=source_map[1],
                           x=TILE[0], y=TILE[1], item=RUBY),
            (),
        )
    world = SimpleNamespace(
        collect_sources=lambda _snap, _item: (_gem_source(),),
        view=lambda _snap: None,
    )
    if nested:
        return FieldBuilder(field_menu=False, objectives=objectives, world=world)
    return objectives, world


def _state_at(player_xy: tuple[int, int], with_gem_obj: bool = True,
              identity_map: tuple[int, int] = B5F):
    state = _state(())
    blocks = list(state.grid.blocks)
    blocks = [0] * len(blocks)  # fully walkable pedestal room (emission does not depend on it)
    state = state.model_copy(update={
        "identity": state.identity.model_copy(update={
            "group": identity_map[0], "number": identity_map[1],
            "name": "Mt Ember, Ruby Path B5F"}),
        "grid": state.grid.model_copy(update={"blocks": tuple(blocks)}),
    })
    p = state.player.model_copy(update={
        "avatar_x": player_xy[0], "avatar_y": player_xy[1],
        "x": player_xy[0], "y": player_xy[1],
        "save_x": player_xy[0], "save_y": player_xy[1],
        "prev_x": player_xy[0], "prev_y": player_xy[1]})
    objects = ()
    if with_gem_obj:
        # The hidden gem-giver sits at its ROM position (7,7); it is hidden (flag 138 SET)
        # so it is genuinely absent from the live object list -- the claim is authorized by
        # the ROM collect-source proof, not by a live object.
        gem = _object(LOCAL_ID, role="npc", x=ROM_XY[0], y=ROM_XY[1],
                      hidden_flag_id=138, hidden_flag_set=True)
        gem = gem.model_copy(update={"blocks_tile": False})
        objects = (gem,)
    return state.model_copy(update={"player": p, "objects": objects})


def _frame(player_xy: tuple[int, int], *, identity_map: tuple[int, int] = B5F):
    builder = _builder(player_xy)
    snap = snapshot().model_copy(update={"map": _state_at(player_xy, identity_map=identity_map)})
    ctx = BuildContext(
        snapshot=snap,
        scene=SceneResult(scene_id="field.free", confidence=1, detector="synthetic"),
        goal_id="collect_ruby",
    )
    return builder.build(ctx)


def test_sealed_b5f_pedestal_emits_in_place_claim_option():
    """LIVE B5F geometry (2026-12-04): the claimable hidden gem-giver's recorded ROM position
    is (7,7), but the reachable pedestal tile the player stands on is (7,3).  A claimable hidden
    source on the player's current map must still emit a chooseable in-place ``claim`` even
    though the source x/y differ from the stand tile -- the frame gap after the walk-fallback."""
    draft = _frame(TILE)
    claim = [o for o in draft.options if o.id == "claim:%d" % LOCAL_ID and o.chooseable]
    assert claim, "no chooseable claim option on the B5F pedestal: %s" % [
        o.id for o in draft.options]
    option = claim[0]
    assert option.executor_ref == "field.claim_collect"
    assert option.postcondition_ref == "field.obstacle_cleared"
    assert option.facts.get("serves_goal") is True
    assert set(option.facts.get("claimable_collect_npcs") or ()) == {LOCAL_ID}
    assert (option.facts.get("target") or {}).get("local_id") == LOCAL_ID


def test_claim_option_only_emits_on_source_map():
    """The in-place claim must not surface when the player is on a DIFFERENT map than the
    claimable collect source (the source's map gate, not a loose global claim)."""
    other_map = (B5F[0], B5F[1] + 1)
    draft = _frame(TILE, identity_map=other_map)
    assert not any(o.id.startswith("claim:") for o in draft.options)


def test_claim_executor_repositions_to_source_tile_before_a_press():
    """Round-3 regression (live-0559): field.claim_collect must NOT zero-step A-press at the
    player's stand tile (7,3)/(8,11) -- that opens no gem dialog (E_WAIT_TIMEOUT_FRAMES).  Its
    approaches must instead be anchored on the source's TRUE trigger tile (7,7) so the walk
    planner repositions before the single A: a stand adjacent to (7,7) and the source tile
    itself, never the player's host tile."""
    import pokegent.actions.field.macros as M
    import pokegent.actions.field.nav as N

    assert TILE != ROM_XY  # the premise: player is NOT on the source tile
    state = _state_at(TILE)  # player at (7,3), gem hidden at (7,7)
    nav = N.Navigator(state)
    approaches = M.FieldMacros._claim_collect_approaches(nav, *ROM_XY)
    stands = {a.stand for a in approaches}
    # repositioning: at least one stand must be ADJACENT to the trigger tile (7,7)...
    assert any(
        abs(sx - ROM_XY[0]) + abs(sy - ROM_XY[1]) == 1 for (sx, sy) in stands
    )
    # ...and the source tile itself is included (stand-on-trigger case).
    assert ROM_XY in stands
    # never anchored on the player's arbitrary host tile.
    assert TILE not in stands


def test_no_claim_without_rom_proof_for_hidden_source():
    """Without the ROM collect-source proof the hidden source is never surfaced as a claim,
    preserving the generic hidden-flag refusal for non-claimable objects."""
    objectives, _world = _builder(TILE, nested=False)
    world = SimpleNamespace(collect_sources=lambda _s, _i: (), view=lambda _s: None)
    builder = FieldBuilder(field_menu=False, objectives=objectives, world=world)
    snap = snapshot().model_copy(update={"map": _state_at(TILE)})
    ctx = BuildContext(
        snapshot=snap,
        scene=SceneResult(scene_id="field.free", confidence=1, detector="synthetic"),
        goal_id="collect_ruby",
    )
    draft = builder.build(ctx)
    assert not any(o.id.startswith("claim:") for o in draft.options)
