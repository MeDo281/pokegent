"""The 'parked' relaxation must never claim a frame while a warp is pending.

Issue 487 (follow-up to 486). ``field/evidence.classify`` currently relaxes a
bytecode script that is sitting in waitstate with the controls released: the
game's own overworld loop reads the d-pad while it waits, so the frame is
treated as a decision-ready ``field.free`` (the 'parked' relaxation, made to
resolve the live-0415 Kindle Road Rock Smash stall).

But when ``ui.field.warp_pending`` is set, a map transition is mid-flight:
``Task_WarpAndLoadMap`` is on the stack or the map load is starting. Claiming a
decision-ready ``field.free`` there is wrong -- the player is not parked, they
are being carried toward a warp/reachable navigation and the runner must not
treat the frame as a free controllable overworld. The guard: exclude the
'parked' relaxation when ``warp_pending`` is True, so a running-but-parked
script that is also mid-warp is NOT classified ``field.free``.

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


def _parked_snapshot(
    *,
    warp_pending: bool | None = None,
    moving: bool | None = False,
    fade_active: bool | None = False,
    forced_movement: bool | None = False,
) -> StateSnapshot:
    """A bytecode script parked in waitstate with the controls released.

    ``script.running=True``, ``status_name="waiting"``, ``mode_name="bytecode"``,
    ``controls_locked=False``: the exact shape of the live-0415 Kindle Road Rock
    Smash aftermath, where the script stayed in waitstate after the battle but
    the game's overworld loop had already released the pad. The map is omitted
    (like the partially-readable transition captures); the classifier never
    needs it before the warp/step/fade branches.
    """
    cb = FnRef(ptr=0x08100001, name="CB2_Overworld", verified=True, thumb_rom=True)
    ui = UiEvidence(
        valid=True,
        callback_id="CB2_Overworld",
        main=MainEvidence(valid=True, confidence=1.0, callback2=cb, in_battle=False),
        tasks=TaskEvidence(valid=True, confidence=1.0, active=(), signatures=(), count=0),
        text=TextEvidence(valid=True, confidence=1.0),
        script=ScriptEvidence(
            valid=True,
            confidence=1.0,
            running=True,
            status_name="waiting",
            mode_name="bytecode",
            controls_locked=False,
        ),
        menu=MenuEvidence(valid=True, confidence=1.0),
        field=FieldEvidence(
            valid=True,
            confidence=1.0,
            fade_active=fade_active,
            moving=moving,
            turning=False,
            forced_movement=forced_movement,
            warp_pending=warp_pending,
        ),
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
            map_num=1,
            map_layout_id=0,
            x=5,
            y=6,
            money=0,
            coins=0,
        ),
        flags=FlagSet(),
        vars=VarTable(),
        ui=ui,
    )


def _detect(snapshot: StateSnapshot):
    regs = Registries.new()
    register_all(regs)
    return regs.detectors.detect(snapshot)


# -- finding (1): a pending warp is never 'parked' ------------------------------------------------


def test_parked_script_with_warp_pending_is_not_parked_free():
    # RED: a parked bytecode-waiting script that is ALSO mid-warp (moving step)
    #   is wrongly claimed field.free/stepping.  GREEN: the warp_pending guard
    #   drops the 'parked' relaxation, so the frame stays busy or None.
    result = _detect(_parked_snapshot(warp_pending=True, moving=True))
    assert result is not None
    assert result.scene_id != "field.free"


def test_parked_script_with_warp_pending_and_fade_is_not_parked_free():
    result = _detect(_parked_snapshot(warp_pending=True, fade_active=True))
    assert result is not None
    assert result.scene_id != "field.free"


# -- finding (2): parked + moving / fade / warp_pending stays busy or None ------------------------


def test_parked_script_with_moving_stays_busy_or_none():
    result = _detect(_parked_snapshot(moving=True))
    assert result is not None
    assert result.scene_id != "field.free"


def test_parked_script_with_fade_active_stays_busy_or_none():
    result = _detect(_parked_snapshot(fade_active=True))
    assert result is not None
    assert result.scene_id != "field.free"


def test_parked_script_plain_still_playable_free():
    # Without any warp/move/fade the relaxation stands: the parked waitstate is
    # decision-ready (the player can walk), so it must stay field.free.
    result = _detect(_parked_snapshot())
    assert result is not None
    assert result.scene_id == "field.free"


# -- finding (2) fixture: live-0415 Kindle Road Rock Smash battle-then-waitstate ------------------


def test_live_0415_rocksmash_aftermath_stays_playable_when_not_mid_warp():
    """The fixture the classifier makes playable (issue 486 contract).

    Kindle Road: EventScript_UseRockSmash ran a Rock Smash, the battle ended,
    the party hit a level-up 78->79, and the script was left sitting in
    waitstate with the controls released. With NO warp pending this is exactly
    the 'parked' case that must resolve to decision-free ``field.free``.
    """
    result = _detect(_parked_snapshot())
    assert result is not None
    assert result.scene_id == "field.free"


def test_live_0415_rocksmash_aftermath_with_warp_pending_is_not_parked():
    """Same live-0415 fixture, but a warp is pending: not parked, not free.

    The pending warp overrides the relaxation -- the player is not decision-free,
    they are heading into a map transition, so the frame must not read as the
    controllable ``field.free`` the 486 relaxation enables.
    """
    result = _detect(_parked_snapshot(warp_pending=True))
    assert result is not None
    assert result.scene_id != "field.free"
