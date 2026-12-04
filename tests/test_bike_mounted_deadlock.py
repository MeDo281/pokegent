"""A mounted player must never be left without a way to move (live Four Island deadlock).

The live run selected ``bike_on`` on a tiny shore strip, the objective completed in the same
second, and the next ``field.free`` frame offered only items/menu/teach choices: every walking
tile was blocked, Surf options deliberately return nothing while biking, and the immediate
bike-off guard had moved ``bike_off`` to diagnostics.  These fixtures reproduce both causes:
the guard blocking the only movement option, and ``bike.options`` offering no dismount at all
once the objective is gone.
"""

from test_field_targets_hidden_flags import _state as _base_state
from test_probe_primitives import snapshot

from pokegent.actions.field import bike
from pokegent.actions.field.builder import FieldBuilder
from pokegent.events import MemoryEventLog
from pokegent.games.gen3.firered.reader.schemas import BagItem, BagPocket
from pokegent.loop import Runner, RunnerConfig
from pokegent.options.models import DecisionFrame, Legality, Option, fingerprint
from pokegent.options.registry import BuildContext
from pokegent.pipeline import Perception, PerceptionKind
from pokegent.state.scenes import SceneResult

BICYCLE_ITEM_ID = 360


def _mounted_state(*, blocked: bool) -> object:
    state = _base_state(())
    state = state.model_copy(update={
        "identity": state.identity.model_copy(
            update={"biking_allowed": True, "cave": 0}
        ),
        "player": state.player.model_copy(update={"biking": True, "surfing": False}),
    })
    if blocked:
        state = state.model_copy(update={
            "grid": state.grid.model_copy(
                update={"blocks": tuple(0x3FF for _ in state.grid.blocks)}
            )
        })
    return state


def _mounted_snapshot(state):
    return snapshot().model_copy(update={
        "map": state,
        "registered_item": BICYCLE_ITEM_ID,
        "bag": (
            BagPocket(
                pocket="key_items",
                capacity=30,
                items=(BagItem(item_id=BICYCLE_ITEM_ID, quantity=1),),
            ),
        ),
    })


def _build(state):
    return FieldBuilder(field_menu=False).build(
        BuildContext(
            snapshot=_mounted_snapshot(state),
            scene=SceneResult(scene_id="field.free", confidence=1, detector="synthetic"),
        )
    )


def _option(option_id, *, executor, legality=Legality.LEGAL, facts=None):
    return Option(
        id=option_id,
        label=option_id,
        description=option_id,
        legality=legality,
        facts=facts or {},
        executor_ref=executor if legality.chooseable else None,
        verb="DISMOUNT_BICYCLE" if option_id == "bike_off" else None,
    )


def _non_movement_options():
    """The live frame's surviving choices: bag items, party swap, teach and the START menu."""
    return (
        _option("item:13:none", executor="item.use"),
        _option("open_start", executor="field.open_start"),
        _option("swap:00000001", executor="field.swap_party"),
        _option("teach:289", executor="item.teach"),
        _option("face:N", executor="field.face"),
    )


def _frame(options):
    return DecisionFrame.from_options(
        options,
        decision_id="dec-bike-deadlock",
        run_id="synthetic",
        snapshot_seq=1,
        scene_id="field.free",
        scene_confidence=1.0,
        state_fingerprint=fingerprint("field.free", seq=1),
    )


def _runner():
    class _Executor:
        perceiver = True
        actor = None

    class _Decider:
        def decide(self, _frame):
            raise AssertionError("the guard test never decides")

    return Runner(
        decider=_Decider(),
        executor=_Executor(),
        events=MemoryEventLog("synthetic"),
        perceiver=object(),
        config=RunnerConfig(),
    )


def _guarded(options, state):
    runner = _runner()
    snap = _mounted_snapshot(state)
    runner._last_bike_on_position = runner._player_position(snap)
    perception = Perception(
        PerceptionKind.READY,
        snap,
        SceneResult(scene_id="field.free", confidence=1, detector="synthetic"),
        _frame(options),
    )
    return runner._guard_immediate_bike_off(perception)


def test_builder_offers_dismount_when_a_mounted_player_has_no_move():
    draft = _build(_mounted_state(blocked=True))
    chosen = {option.id: option for option in draft.options if option.chooseable}

    assert "bike_off" in chosen
    assert chosen["bike_off"].legality is Legality.LEGAL
    assert chosen["bike_off"].executor_ref == "field.toggle_bike"
    assert chosen["bike_off"].postcondition_ref == "field.bike_off"


def test_builder_leaves_a_mounted_player_with_tiles_alone():
    draft = _build(_mounted_state(blocked=False))
    chooseable = {option.id for option in draft.options if option.chooseable}

    assert any(option_id.startswith("tile:") for option_id in chooseable)
    assert "bike_off" not in chooseable


def test_guard_keeps_blocking_when_another_movement_option_exists():
    state = _mounted_state(blocked=True)
    perception = _guarded(
        (
            _option("bike_off", executor="field.toggle_bike"),
            _option("tile:1:1", executor="field.walk_to"),
        ),
        state,
    )

    assert "bike_off" not in {option.id for option in perception.frame.chooseable()}
    assert "tile:1:1" in {option.id for option in perception.frame.chooseable()}
    blocked = next(option for option in perception.frame.diagnostics if option.id == "bike_off")
    assert blocked.legality is Legality.UNAVAILABLE


def test_guard_keeps_dismount_when_nothing_else_moves_the_player():
    state = _mounted_state(blocked=True)
    perception = _guarded(
        (_option("bike_off", executor="field.toggle_bike"), *_non_movement_options()),
        state,
    )

    assert "bike_off" in {option.id for option in perception.frame.chooseable()}
    assert "bike_off" not in {option.id for option in perception.frame.diagnostics}
    assert perception.kind is PerceptionKind.READY


def test_bike_policy_counts_only_real_movement_as_an_alternative():
    bike_off = _option("bike_off", executor="field.toggle_bike")
    tile = _option("tile:1:1", executor="field.walk_to")
    warp = _option("warp:0:0:0", executor="field.enter_warp")
    surf = _option("surf:1:127", executor="field.start_surf")

    assert not bike.moves_player(bike_off)
    assert bike.moves_player(tile) and bike.moves_player(warp) and bike.moves_player(surf)
    assert not any(bike.moves_player(option) for option in _non_movement_options())


def test_mounted_objective_map_with_only_fly_still_gets_dismount():
    """Mounted on the objective's own map, with Fly chooseable but no ground walk/warp/surf.

    ``field.use_fly`` relocates to another map, not on the objective map in front of a
    nav-blocked avatar. The dismount fallback must not treat it as a way to move, else a
    mounted player on the objective map frame-spins with no bike_off (roadmap #523).
    """
    state = _mounted_state(blocked=True)
    snap = _mounted_snapshot(state)
    composed = (
        _option("fly:cerulean", executor="field.use_fly"),
        *_non_movement_options(),
    )
    result = bike.ensure_dismount_fallback(composed, snap, state)
    chooseable = {option.id for option in result if option.chooseable}

    assert "bike_off" in chooseable


def test_mounted_objective_map_with_dig_alone_still_gets_dismount():
    """Same guarantee for field.use_dig_teleport, which also leaves the current map."""
    state = _mounted_state(blocked=True)
    snap = _mounted_snapshot(state)
    composed = (
        _option("dig:escaperope", executor="field.use_dig_teleport"),
        *_non_movement_options(),
    )
    result = bike.ensure_dismount_fallback(composed, snap, state)
    chooseable = {option.id for option in result if option.chooseable}

    assert "bike_off" in chooseable
