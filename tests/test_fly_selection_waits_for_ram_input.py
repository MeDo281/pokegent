"""Regression: Fly selection must WAIT for a RAM-verified cursor, not assume it after one frame.

Defect #5: every Fly attempt raised "Fly-map cursor is not RAM-verified for selection"
(actions/field/macros.py:2804).  The executor's pre-select gate only waited for the palette
fade and for ``Task_FlyMap`` to be *installed*, then advanced exactly one frame and asserted
``input_ready``.  But Task_FlyMap states 0..3 build the region map asynchronously over many
frames, so one frame after the fade the cursor is still building (``input_ready`` False) --
the hard raise fired every single time, and the intended fallback was never reached.

Expected behaviour: while ``Task_FlyMap`` is present and the cursor is still building, the
selection gate keeps waiting (bounded) until ``fly_map.input_ready is True``; it must never
raise merely because the map has not finished loading.

The test drives the real ``FieldMacros.use_fly`` generator, stubbing the start-menu / party /
action-menu navigation so the macro reaches its FlyMap gate, then feeds a scripted snapshot
sequence: building cursor -> building cursor -> RAM-verified cursor.  On the unmodified code
the single-frame ``Advance`` causes the immediate raise (RED); on the fixed code the gate
waits for the verified cursor and the selection proceeds (GREEN).

Synthetic, no ROM, no local game data.
"""

from types import SimpleNamespace

import pytest

from pokegent.actions._exec.models import Advance, Tap, WaitUntil
from pokegent.actions.field import fly, macros
from pokegent.actions.field.macros import FieldMacros
from pokegent.pipeline import Observation

DEST = fly.FlyDestination(
    mapsec=7,
    name="DemoCity",
    map_key=(1, 2),
    landing=(0, 0),
    visited_flag=3,
    cell=(5, 5),
)


def _scene(sid="menu.fly_map"):
    return SimpleNamespace(scene_id=sid)


def _task():
    return SimpleNamespace(func=SimpleNamespace(name="Task_FlyMap"))


def _fly_map(*, ready):
    return SimpleNamespace(
        input_ready=True if ready else False,
        cursor_x=DEST.cell[0],
        cursor_y=DEST.cell[1],
        selected_mapsec=DEST.mapsec,
        selected_type=2,  # MAPSECTYPE_VISITED
        state=4 if ready else 3,
    )


def _snap(*, ready, scene="menu.fly_map", mapped=False):
    if scene == "dialog.yes_no":
        menu = SimpleNamespace(cursor_pos=0, min_cursor_pos=0)
    else:
        menu = None
    ui = SimpleNamespace(
        valid=True,
        field=SimpleNamespace(fade_active=False),
        tasks=SimpleNamespace(active=[_task()]),
        fly_map=_fly_map(ready=ready),
        menu=SimpleNamespace(menu=menu) if menu is not None else SimpleNamespace(),
    )
    return SimpleNamespace(
        ui=ui,
        scene=_scene(scene),
        map=(
            SimpleNamespace(identity=SimpleNamespace(group=1, number=2))
            if mapped
            else None
        ),
    )


def _drive(gen, snapshots):
    """Drive a field macro generator like the executor, feeding scripted snapshots.

    A ``StopIteration`` means the macro finished its selection normally; the caller then
    passes. Any other exception (the defect's RuntimeError) propagates to the test.
    """
    it = iter(snapshots)
    try:
        step = next(gen)
    except StopIteration:
        return
    while True:
        if isinstance(step, WaitUntil):
            parked = True
            while parked:
                snap = next(it, None)
                if snap is None:
                    return
                obs = Observation(snap, snap.scene)
                if step.predicate(obs):
                    try:
                        step = gen.send(obs)
                    except StopIteration:
                        return
                    parked = False
        elif isinstance(step, (Advance, Tap)):
            snap = next(it, None)
            if snap is None:
                return
            try:
                step = gen.send(Observation(snap, snap.scene))
            except StopIteration:
                return
        else:  # pragma: no cover - defensive
            raise AssertionError(f"unexpected step: {step!r}")


def _stub_start(cls, ctx, wanted):
    yield from ()  # contributes no steps
    return _stub_obs()


def _stub_party_slot(cls, ctx, obs, slot, *, generic=False):
    yield from ()  # contributes no steps
    return _stub_obs()


def _stub_select_menu_entry(obs, *args, **kwargs):
    yield from ()  # contributes no steps
    return _stub_obs()


def _stub_obs():
    # A plausible party action-menu frame so the navigation helpers before the FlyMap gate
    # pass: party action list built, a menu cursor, and the selection-input task live.
    ui = SimpleNamespace(
        valid=True,
        field=SimpleNamespace(fade_active=False),
        tasks=SimpleNamespace(
            active=[SimpleNamespace(func=SimpleNamespace(name="Task_HandleSelectionMenuInput"))]
        ),
        menu=SimpleNamespace(
            party=SimpleNamespace(action_ids=(1, 2), slot_id=0),
            menu=SimpleNamespace(
                cursor_pos=0, min_cursor_pos=0, max_cursor_pos=1,
                window_in_use=True, consistent=True,
            ),
        ),
        fly_map=_fly_map(ready=True),
    )
    return Observation(SimpleNamespace(ui=ui, scene=_scene("menu.fly_map")), _scene("menu.fly_map"))


def _ctx():
    return SimpleNamespace(
        args={
            "destination_group": DEST.map_key[0],
            "destination_number": DEST.map_key[1],
            "party_slot": 0,
        }
    )


@pytest.fixture
def fly_selection(monkeypatch):
    monkeypatch.setattr(fly, "DESTINATIONS_BY_KEY", {DEST.map_key: DEST})
    # Short-circuit the start-menu / party / action-menu navigation so the exercising of
    # ``use_fly`` reaches its FlyMap input gate directly and deterministically.
    monkeypatch.setattr(FieldMacros, "_select_start", classmethod(_stub_start))
    monkeypatch.setattr(FieldMacros, "_select_party_slot", classmethod(_stub_party_slot))
    monkeypatch.setattr(macros, "select_menu_entry", _stub_select_menu_entry)
    return FieldMacros()


def test_fly_selection_waits_for_building_cursor_until_ram_verified(fly_selection):
    # Two frames while the region map is still building (input_ready False), then the cursor
    # becomes RAM-verified in its input state.  The gate must WAIT through the build, not raise.
    snapshots = [
        _snap(ready=False),   # Task_FlyMap present, map still building
        _snap(ready=False),   # ... and again the next frame
        _snap(ready=True),    # state 4: HandleRegionMapInput owns the cursor
        _snap(ready=True, scene="dialog.yes_no"),
        _snap(ready=True, scene="dialog.yes_no"),
        _snap(ready=True, mapped=True),
    ]
    _drive(fly_selection.use_fly(_ctx()), snapshots)  # raises (RED) if it still assumes 1 frame
