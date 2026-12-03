"""Regression: a pushable boulder must offer a legal Strength approach once Strength is armed.

Live 2026-12-02 (run live-0481, MtEmber_Summit, objective catch_moltres_summit_collect): the
engine offered zero movement options because ``state.strength_active`` (FLAG_SYS_USE_STRENGTH, a
persistent system flag set the first time the player ever used Strength) suppressed every
pushable-boulder ``strength:<N>`` approach as ``unavailable="strength_already_active"``.  Arming
Strength once, anywhere, is not the same as pushing a boulder: a boulder only clears when it
physically moves off its tile.  Synthetic MapState, no ROM.

The bug being pinned is the too-broad guard at ``builder.py:2531-2534`` and the boulder
completion ``strength_active`` at ``obstacles.py:92-103``; it must surface ``strength:<N>`` as an
available/legal option once the capability is known, available and Strength is armed.
"""
from types import SimpleNamespace

from test_boulder_plan_cache_geometry import _state
from test_probe_primitives import snapshot

from pokegent.actions.field.builder import FieldBuilder
from pokegent.games.gen3 import mechanics_constants as K
from pokegent.games.gen3 import mechanics_ids as I
from pokegent.games.gen3.firered.reader.schemas import FlagSet
from pokegent.options.models import Legality
from pokegent.options.registry import BuildContext
from pokegent.state.scenes import SceneResult


def _armed_snapshot():
    """Player adjacent to one pushable boulder, Strength known+available and already armed."""
    state = _state().model_copy(update={"strength_active": True})
    base = snapshot()
    party = (
        SimpleNamespace(
            slot=0, species=146, moves=(SimpleNamespace(move_id=I.MOVE_STRENGTH, pp=15),),
        ),
    )
    snap = base.model_copy(
        update={
            "map": state,
            "party": party,
            "player": base.player.model_copy(update={"badges": (K.BADGE_RAINBOW,)}),
            "flags": FlagSet(set_ids=(0x82C,)),
        }
    )
    return snap


def _options(snap):
    return FieldBuilder(field_menu=False).build(
        BuildContext(snapshot=snap, scene=SceneResult(scene_id="field.free", confidence=1))
    ).options


def test_pushable_boulder_approach_is_legal_when_strength_already_active():
    snap = _armed_snapshot()
    assert snap.map.strength_active is True

    boulder = [o for o in _options(snap) if o.id == "strength:1"]
    assert boulder, "a pushable boulder approach option must be offered when Strength is armed"
    option = boulder[0]
    assert option.chooseable, "the boulder push must be chooseable, not suppressed"
    assert option.legality is Legality.LEGAL, option.legality
    assert "strength_already_active" not in str(option.facts.get("reason", ""))


def test_boulder_completion_requires_the_object_to_move():
    """Assert the boulder mechanic clears on object_gone, not merely an armed flag."""
    from pokegent.games.gen3.firered.maps.obstacles import KINDS

    boulder = KINDS["boulder"]
    assert boulder.completion == "object_gone", (
        "a boulder only clears when it physically moves off its tile, not when Strength is armed"
    )
