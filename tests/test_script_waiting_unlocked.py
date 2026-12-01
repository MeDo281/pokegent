"""live-0417/0418 (2026-12-01): a field script waits (waitstate after a Rock Smash encounter, script
pointer inside EventScript_UseRockSmash) with the controls NOT locked, no printer and only ambient
tasks (Task_RunPerStepCallback, Task_RunTimeBasedEvents, Task_WeatherMain). No detector claimed it,
the runner escalated unknown_scene five times and the unit went down."""

from test_field_start_menu_entry import _snap, _ui

from pokegent.actions.menu.dialog import evidence as E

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


def test_unlocked_waiting_bytecode_script_is_a_busy_wait_not_unknown():
    verdict = E.classify(_snap_with_script())
    assert verdict is not None
    assert verdict.scene_id == E.SCRIPTED_MOVEMENT
    assert verdict.busy


def test_finished_or_running_free_field_is_not_claimed_by_this_wait():
    assert E.classify(_snap_with_script(running=False, status=0, status_name="shutdown")) is None
    assert E.classify(_snap_with_script(status=2, status_name="running")) is None
