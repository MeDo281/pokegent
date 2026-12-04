"""Synthetic regression (#523): a mounted player on the objective's own map, with only
Fly/Dig as a 'movement' offer, must still get a dismount escape instead of frame-spinning.

Live 2026-12-04: the player rode the Bicycle on the map the objective targets.  The only
movement-class options left were Fly (and Dig).  ``ensure_dismount_fallback`` counted
``field.use_fly`` as a way to move (it is in MOVEMENT_EXECUTORS), so it decided the mounted
player could still move and offered NO ``bike_off``.  The frame span with neither a ground
walk/warp/surf nor a dismount.  ``bike.options`` deliberately returns [] when goal == here
and biking is allowed, so the builder relies entirely on the fallback to surface the escape.

These tests exercise the same composed-frame shapes the builder feeds to
``ensure_dismount_fallback`` at builder.py (line ~938).
"""

from test_field_targets_hidden_flags import _state as _base_state
from test_probe_primitives import snapshot

from pokegent.actions.field import bike
from pokegent.options.models import Legality, Option

BICYCLE_ITEM_ID = 360


def _mounted_state(*, blocked: bool) -> object:
    """A mounted player parked on the objective's current map (group 0, number 0)."""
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
    """Composed frame already lost the walk/warp/surf offers; only Fly/Dig and menu remain."""
    from pokegent.games.gen3.firered.reader.schemas import BagItem, BagPocket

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


def _option(option_id, *, executor, legality=Legality.LEGAL, verb=None):
    return Option(
        id=option_id,
        label=option_id,
        description=option_id,
        legality=legality,
        facts={},
        executor_ref=executor if legality.chooseable else None,
        verb=verb,
    )


def _menu_only_options():
    """Non-movement choices that survive a blocked shore strip."""
    return (
        _option("item:13:none", executor="item.use"),
        _option("open_start", executor="field.open_start"),
    )


def _current_map_with_only_fly():
    """The live #523 frame: mounted on the objective map, only Fly left as a 'move'."""
    state = _mounted_state(blocked=True)
    snap = _mounted_snapshot(state)
    composed = (
        _option("fly:cerulean", executor="field.use_fly"),
        _option("dig:escaperope", executor="field.use_dig_teleport"),
        *_menu_only_options(),
    )
    return composed, snap, state


def test_mounted_current_map_with_only_fly_offers_dismount_escape():
    """Mounted on the objective's map, Fly/Dig up but no ground move: bike_off must surface."""
    composed, snap, state = _current_map_with_only_fly()
    result = bike.ensure_dismount_fallback(composed, snap, state)
    chooseable = {option.id for option in result if option.chooseable}
    assert "bike_off" in chooseable
    bike_off = next(option for option in result if option.id == "bike_off")
    assert bike_off.legality is Legality.LEGAL
    assert bike_off.executor_ref == "field.toggle_bike"
    assert bike_off.postcondition_ref == "field.bike_off"


def test_fly_and_dig_are_not_ground_moves():
    """The dismount decision must not treat Fly/Dig as a way to move on this map."""
    fly = _option("fly:x", executor="field.use_fly")
    dig = _option("dig:y", executor="field.use_dig_teleport")
    tile = _option("tile:1:1", executor="field.walk_to")
    # Fly/Dig still count as 'moves player', but never as a *ground* move.
    assert bike.moves_player(fly) and bike.moves_player(dig)
    assert not bike._has_ground_move(fly)
    assert not bike._has_ground_move(dig)
    assert bike._has_ground_move(tile)
