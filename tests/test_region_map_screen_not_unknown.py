"""Regression: the field TOWN MAP (SELECT / START>TOWN MAP) must not escalate scene.unknown.

The town map and the Fly destination screen share the ``CB2_RegionMap`` (0x080C08B4)
callback; they are distinguished by ``Task_FlyMap``. The field family only claims
``menu.fly_map`` when ``Task_FlyMap`` is active (or ``CB2_OpenRegionMap`` while loading),
so the *plain* town map - ``CB2_RegionMap`` with no Fly task - is not claimed by the field
family. On the system_flow side ``region_map`` is not a corroborated ``_GENERIC_MENU_TYPES``
entry, so ``classify_generic`` returns None and the frame escalates ``scene.unknown`` /
``no_detector_matched`` on every restart, feature-identical to the bag-open and PC-item
freezes (#postgame_busy 90919c2, #bag_open 7adcd86).

The fix contract mirrors the bag fix: claim ``CB2_RegionMap`` as a non-busy ``menu.open``
region-map scene (menu='region_map', phase='region_map') so B backs out to the field and a
bounded decision frame builds, instead of ``scene.unknown``. When ``Task_FlyMap`` is active
the field ``menu.fly_map`` detector (specificity 30) out-ranks ``menu.open`` (1) and owns the
screen, so the generic claim stays inert on the Fly flow. Battle path untouched.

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


def _task_info(slot: int, name: str, ptr: int):
    from pokegent.games.gen3.firered.reader.ui_schemas import TaskInfo

    return TaskInfo(
        slot=slot,
        func=FnRef(ptr=ptr, name=name, verified=True, thumb_rom=True),
        priority=0,
        prev=-1,
        next=-1,
        data=(),
    )


def _map_snapshot(task_name: str | None = None) -> StateSnapshot:
    cb = FnRef(ptr=0x080C08B4, name="CB2_RegionMap", verified=True, thumb_rom=True)
    active = (_task_info(0, task_name, 0x080C4F08),) if task_name else ()
    ui = UiEvidence(
        valid=True,
        callback_id="CB2_RegionMap",
        main=MainEvidence(valid=True, confidence=1.0, callback2=cb, in_battle=False),
        tasks=TaskEvidence(valid=True, confidence=1.0, active=active, signatures=(), count=0),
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
            name="T",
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


def test_town_map_callback_claimed_not_unknown():
    """SELECT / START>TOWN MAP (CB2_RegionMap, no Fly task): not scene.unknown."""
    regs = Registries.new()
    register_all(regs)
    scene = regs.detectors.detect(_map_snapshot())
    assert scene.scene_id == "menu.open"  # the scene the fix should claim
    assert scene.busy is False


def test_town_map_is_not_the_fly_destination_screen():
    """With Task_FlyMap present the field family still owns the screen (menu.fly_map)."""
    regs = Registries.new()
    register_all(regs)
    scene = regs.detectors.detect(_map_snapshot(task_name="Task_FlyMap"))
    assert scene.scene_id == "menu.fly_map"
