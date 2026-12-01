"""live-0415..0422 (2026-12-01): a Rock Smash battle ended and the field script stayed in waitstate
(script pointer inside EventScript_UseRockSmash) with the controls NOT locked, no printer and only
ambient tasks (Task_RunPerStepCallback, Task_RunTimeBasedEvents, Task_WeatherMain). No detector
claimed it (unknown_scene x5); a busy claim never resolved (BUSY_STUCK). The game reads the pad in
that state, so it is a normal controllable field."""

from test_field_start_menu_entry import _snap, _ui

from pokegent.actions.field import evidence as FE
from pokegent.actions.menu.dialog import evidence as DE

AMBIENT = [
    {"slot": s, "func": {"ptr": ptr, "name": None, "verified": False}, "priority": 80,
     "prev": 0xFE, "next": 0xFF, "data": [0] * 16}
    for s, ptr in enumerate((0x08079E0D, 0x0806E811, 0x0806E83D))
]


def _snap_with_script(**script):
    ui = _ui()
    base = {"valid": True, "confidence": 1, "running": True, "status": 1, "status_name": "waiting",
            "mode": 1, "mode_name": "bytecode", "controls_locked": False, **script}
    ui = ui.model_copy(update={
        "script": type(ui.script).model_validate(base),
        "tasks": type(ui.tasks).model_validate({"valid": True, "confidence": 1, "active": AMBIENT}),
    })
    return _snap(ui=ui)


def test_parked_unlocked_waiting_script_is_a_free_field():
    verdict = FE.classify(_snap_with_script())
    assert verdict is not None
    assert verdict.scene_id == FE.FREE
    assert not verdict.busy
    assert DE.classify(_snap_with_script()) is None  # no competing busy claim


def test_locked_or_running_scripts_still_hold_the_field():
    assert FE.classify(_snap_with_script(controls_locked=True)) is None
    assert FE.classify(_snap_with_script(status=2, status_name="running")) is None
    assert FE.classify(_snap_with_script(mode=2, mode_name="native")) is None
