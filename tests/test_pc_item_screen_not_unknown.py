"""Regression: the Player's PC item-storage list screen must not escalate as scene.unknown.

Symptom (live-0595/0596/0597, incident E_SCENE_UNKNOWN on a Champion-defeated save):
every resume stalls at step 2 with ``agent_frames 0`` and ``scene.unknown`` /
``E_SCENE_UNKNOWN``, reason ``no_detector_matched``, on a save whose final state was sitting at
the Player's PC (Item PC) item-storage list. The M2.1 ``ui.main.callback2`` reports
``fn:0x0810D470`` which the pret/pokefirered public FireRed USA Rev 0 symbol map names
``ItemPc_MainCB`` (item_pc.c: the Player's PC item list / withdraw-deposit screen) with the
item-list task ``Task_ItemPcMain`` (0x0810DEA0) and ``Task_ScrollIndicatorArrowPair``
(0x08133BA4).

The field family classifier bails at ``cb != CONTROLLABLE_CALLBACK`` (the callback is not
``CB2_Overworld``), and the PC family cannot claim it because the profile carries no symbol for
``ItemPc_MainCB`` (``callback_name`` returns the ``fn:0x...`` label, and the PC family only
recognises ``CB2_PokeStorage`` plus the field callbacks with ``Task_TopMenu*`` input tasks).
Result: no detector matches, the runner never emits a decision frame, and it escalates
``unknown_scene`` on every resume — feature-identical to PR #519 (Dunsparce Tunnel) in effect,
though the trigger is an unlabelled PC callback, not the field ``map_unavailable`` branch.

The fix contract: teach the system_flow PC family to claim the Item PC list screen as ``pc.main``
(one bounded decision frame; the builder already offers a bounded "Leave the PC" / withdraw /
deposit surface for ``menu=player_pc_items``), and back it with the profile symbols so the
callback is named on a live read.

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
    TaskInfo,
    TextEvidence,
    UiEvidence,
)


def _task(ptr: int, name: str) -> TaskInfo:
    return TaskInfo(
        slot=0,
        priority=0,
        prev=0,
        next=0,
        data=(),
        func=FnRef(ptr=ptr, name=name, verified=True, thumb_rom=True),
    )


def _item_pc_snapshot() -> StateSnapshot:
    """A snapshot whose M2.1 callback is the Item PC list screen (ItemPc_MainCB)."""
    cb = FnRef(ptr=0x0810D470, name="ItemPc_MainCB", verified=True, thumb_rom=True)
    tasks = TaskEvidence(
        valid=True,
        confidence=1.0,
        active=(_task(0x0810DEA0, "Task_ItemPcMain"),
                _task(0x08133BA4, "Task_ScrollIndicatorArrowPair")),
        signatures=(),
        count=2,
    )
    ui = UiEvidence(
        valid=True,
        callback_id="ItemPc_MainCB",
        menu_type="list",
        main=MainEvidence(valid=True, confidence=1.0, callback2=cb, in_battle=False),
        tasks=tasks,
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


def test_item_pc_callback_is_claimed_not_unknown():
    regs = Registries.new()
    register_all(regs)
    scene = regs.detectors.detect(_item_pc_snapshot())
    assert scene.scene_id == "pc.main"  # the scene the fix should claim
    assert scene.busy is False
