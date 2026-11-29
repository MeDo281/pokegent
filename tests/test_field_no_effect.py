"""Synthetic blocked sides and bike modes must not offer ineffective choices."""
from types import SimpleNamespace

import pytest
from test_boulder_plan_cache_geometry import _object, _state

from pokegent.actions.field import bike
from pokegent.actions.field.builder import FieldBuilder
from pokegent.games.gen3.firered.maps.map_behaviors import MB
from pokegent.games.gen3.firered.maps.map_schema import BgEventInfo
from pokegent.options.models import Legality


@pytest.mark.parametrize("target", ["wall", "npc", "boulder", "sign", "hidden_item",
                                    "MB_COUNTER", "MB_PC", "MB_POND_WATER",
                                    "MB_JUMP_EAST", "MB_WARP_DOOR"])
def test_only_interactable_blocked_sides_offer_facing(target):
    state = _state(walls=((2, 9),), facing="S")
    if target in ("npc", "boulder"):
        state = state.model_copy(update={"objects": (_object(2, 2, 9, role=target),)})
    elif target in ("sign", "hidden_item"):
        event = BgEventInfo(index=0, x=2, y=9, elevation=3, kind_id=0,
                            kind=target, sign_facing=None, hidden_item=None, script_ptr=None)
        state = state.model_copy(update={"bg_events": (event,)})
    elif target.startswith("MB_"):
        state = state.model_copy(update={"grid": state.grid.model_copy(
            update={"attributes": ((1, MB[target]),)})})
    option = next(o for o in FieldBuilder._face_options(state) if o.id == "face:N")
    assert option.chooseable is (target != "wall")
    if target == "wall":
        assert option.legality == Legality.UNAVAILABLE
        assert option.facts["reason"].startswith("no_effect")


@pytest.mark.parametrize("allowed,surfing,biking,want", [
    (False, False, False, None), (True, True, False, None),
    (True, False, False, "bike_on"), (True, False, True, "bike_off"),
])
def test_bike_choices_require_effective_mode_change(allowed, surfing, biking, want):
    state = _state()
    state = state.model_copy(update={
        "identity": state.identity.model_copy(update={"biking_allowed": allowed}),
        "player": state.player.model_copy(update={"surfing": surfing, "biking": biking}),
    })
    snap = SimpleNamespace(usable=True, registered_item=360,
        bag=(SimpleNamespace(items=(SimpleNamespace(item_id=360, quantity=1),)),))
    resolved = SimpleNamespace(target=SimpleNamespace(map_key=(92, 8)))
    offered = bike.options(snap, state, resolved)
    assert [o.id for o in offered if o.chooseable] == ([want] if want else [])
    if not biking and (not allowed or surfing):
        assert offered[0].legality == Legality.UNAVAILABLE
        assert offered[0].facts["reason"].startswith("no_effect")
        assert not bike.option_allowed(snap, state, mounting=True, serves=True)


def test_catalog_bicycle_is_unavailable_while_surfing():
    from pokegent.actions.items.options import ItemOptionBuilder

    state = _state()
    state = state.model_copy(update={
        "identity": state.identity.model_copy(update={"biking_allowed": True}),
        "player": state.player.model_copy(update={"surfing": True, "biking": False}),
    })
    snap = SimpleNamespace(map=state, registered_item=360)
    record = SimpleNamespace(
        item_id=360, capability=SimpleNamespace(field_action="bicycle", battle_action=None)
    )
    verdict = ItemOptionBuilder(catalog=None)._without_target(snap, record, "field", None)
    assert verdict.legality == Legality.UNAVAILABLE
