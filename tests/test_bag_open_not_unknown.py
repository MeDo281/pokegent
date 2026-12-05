"""Regression: a field-started bag must not escalate as scene.unknown.

Symptom (live-0603, incident E_SCENE_UNKNOWN): the player child opened the Bag
(Start menu -> BAG) to equip/withdraw the EXP Share onto KADABRA. The field
classifier bails before the bag list is built (the callback is not CB2_Overworld),
and the system_flow generic ``menu.open`` claim only fires once the bag menu has
been corroborated (``ui.menu_type == "bag"``). During the bag-OPENING setup the
active ``callback2`` is ``CB2_BagMenuFromStartMenu`` (0x08107EB8) and then
``CB2_OpenBagMenu`` (0x08107F10) - the ``CB2_BAG_SETUP`` family already known to
the battle family. On the field neither is claimed by any detector, so the runner
reports ``scene.unknown`` / ``no_detector_matched`` and escalates on every restart
feature-identical to PR #519 (Dunsparce Tunnel) in effect, though the trigger is a
bag-open callback, not the field ``map_unavailable`` branch.

The fix contract: name the bag-open callbacks in the profile and add them to the
system_flow REQUIRED_SYMBOLS, then claim them as a non-busy ``menu.open`` bag scene
(``menu='bag', phase='bag_open'``) so the generic system_flow builder produces a
bounded decision frame (B to back out of the bag) instead of ``scene.unknown``.

Synthetic, no ROM.
"""

from __future__ import annotations

from pokegent.actions import Registries, register_all
from pokegent.games.gen3.firered.reader.schemas import (
    FlagSet,
    Health,
    Player,
    StateSnapshot,
    VarTable,
)
from pokegent.games.gen3.firered.reader.ui_schemas import (
    FieldEvidence,
    FnRef,
    MainEvidence,
    MenuEvidence,
    ScriptEvidence,
    TaskEvidence,
    TextEvidence,
    UiEvidence,
)


def _snapshot_with_callback(name: str, ptr: int) -> StateSnapshot:
    cb = FnRef(ptr=ptr, name=name, verified=True, thumb_rom=True)
    ui = UiEvidence(
        valid=True,
        callback_id=name,
        main=MainEvidence(valid=True, confidence=1.0, callback2=cb, in_battle=False),
        tasks=TaskEvidence(valid=True, confidence=1.0, active=(), signatures=(), count=0),
        text=TextEvidence(valid=True, confidence=1.0),
        script=ScriptEvidence(valid=True, confidence=1.0, running=False),
        menu=MenuEvidence(valid=True, confidence=1.0),
        field=FieldEvidence(valid=True, confidence=1.0, fade_active=False),
        confidence={"main": 1.0, "tasks": 1.0, "menu": 1.0, "field": 1.0},
    )
    return StateSnapshot.create(
        rom_profile="firered-us-rev0",
        snapshot_seq=1,
        health=Health(valid=True),
        player=Player(
            name="Test",
            gender="male",
            tid=0,
            sid=0,
            map_group=13,
            map_num=0,
            map_layout_id=0,
            x=0,
            y=0,
            money=0,
            coins=0,
        ),
        flags=FlagSet(),
        vars=VarTable(),
        ui=ui,
    )


# pret/pokefirered.sym (FireRed USA Rev 0): the bag is opened from the Start menu via
# CB2_BagMenuFromStartMenu (0x08107EB8) which hands to CB2_OpenBagMenu (0x08107F10) for
# the graphics/list setup before CB2_BagMenuRun (0x08107EE0) takes over. The battle
# family already recognises the pair as CB2_BAG_SETUP = {0x08107EB8, 0x08107F10}.
FROM_START = "CB2_BagMenuFromStartMenu"
OPEN_BAG = "CB2_OpenBagMenu"


def test_bag_from_start_open_callback_claimed_not_unknown():
    regs = Registries.new()
    register_all(regs)
    scene = regs.detectors.detect(_snapshot_with_callback(FROM_START, 0x08107EB8))
    assert scene.scene_id == "menu.open"  # the scene the fix should claim
    assert scene.busy is False


def test_bag_open_setup_callback_claimed_not_unknown():
    regs = Registries.new()
    register_all(regs)
    scene = regs.detectors.detect(_snapshot_with_callback(OPEN_BAG, 0x08107F10))
    assert scene.scene_id == "menu.open"  # the scene the fix should claim
    assert scene.busy is False
