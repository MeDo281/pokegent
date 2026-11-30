"""Synthetic credits, incremental polling and post-clear reset; no game data."""

import pytest

from pokegent.actions import Registries
from pokegent.actions._exec.executor import Executor
from pokegent.actions._exec.models import ActionStatus
from pokegent.actions.menu.system_flow import layouts as L
from pokegent.actions.menu.system_flow import refs as R
from pokegent.actions.menu.system_flow import symbols as S
from pokegent.actions.menu.system_flow.register import register
from pokegent.errors import ErrorCode
from pokegent.events import EventType, MemoryEventLog
from pokegent.games.gen3.firered.reader.schemas import (
    FlagSet,
    Health,
    Player,
    ReadError,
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
from pokegent.loop import Runner, RunnerConfig, RunStatus
from pokegent.options.models import FirstLegalDecider
from pokegent.pipeline import Perceiver


class Ending:
    def __init__(self, *, clear=True, reset_at=32, stuck=False, pointer=0):
        self.frames = 0
        self.clear, self.reset_at, self.stuck, self.pointer = clear, reset_at, stuck, pointer
        self.stage = "credits"
        self.buttons = []

    def advance_frames(self, frames):
        self.frames += frames
        if self.frames >= self.reset_at and self.stage == "credits":
            self.stage = "reset"
        if not self.stuck and self.frames >= self.reset_at + 120 and self.stage == "reset":
            self.stage = "intro"

    def tap(self, buttons, hold_frames=2, wait_frames=1):
        self.buttons.append(buttons)
        self.stage = {"intro": "title", "title": "menu"}.get(self.stage, "field")
        self.frames += hold_frames + wait_frames
        return hold_frames

    def release_all(self):
        pass

    def read_snapshot_if_changed(self, **kwargs):
        # Same cheap probe used by the live runner: unchanged credits skip full reads.
        return None

    def read_snapshot(self):
        callback = {"credits": S.CREDITS_CALLBACK, "reset": "UnknownReset",
                    "intro": S.INTRO_CALLBACK, "title": S.TITLE_CALLBACK,
                    "menu": S.MAIN_MENU_CALLBACK}.get(self.stage, "UnknownField")
        tasks = ()
        data = [0] * 16
        if self.stage == "title":
            data[L.TITLE_D_SCENE], data[L.TITLE_D_STATE] = L.TITLE_SCENE_RUN, 1
        if self.stage == "menu":
            data[L.MENU_D_TYPE], data[L.MENU_D_CURSOR] = L.MENU_CONTINUE, 0
        if self.stage in {"title", "menu"}:
            tasks = (TaskInfo(slot=0, func=FnRef(ptr=0x08000001, verified=True,
                     name=S.TITLE_TASK if self.stage == "title" else S.MAIN_MENU_INPUT_TASK),
                     priority=0, prev=0, next=0, data=tuple(data)),)
        ui = UiEvidence(valid=True, callback_id=callback,
            main=MainEvidence(valid=True, confidence=1, callback2=FnRef(
                ptr=0x08000001, name=callback, verified=True)),
            tasks=TaskEvidence(valid=True, confidence=1, active=tasks),
            text=TextEvidence(valid=True, confidence=1),
            menu=MenuEvidence(valid=True, confidence=1),
            script=ScriptEvidence(valid=True, confidence=1, running=False, controls_locked=False),
            field=FieldEvidence(valid=True, confidence=1, fade_active=False, prevent_step=False),
            confidence={"main": 1, "tasks": 1})
        health = Health(valid=True) if self.stage == "credits" else Health(valid=False,
            read_errors=(ReadError(subsystem="save_blocks", code="pointer_out_of_ewram",
                                   message="synthetic reset", addr=self.pointer),))
        return StateSnapshot.create(rom_profile="firered-us-rev0", snapshot_seq=self.frames,
            emulator_frame=self.frames, health=health, ui=ui,
            flags=FlagSet(set_ids=(0x82C,) if self.clear else ()) if health.valid else None,
            vars=VarTable() if health.valid else None,
            player=Player(name="Test", gender="male", tid=0, sid=0, map_group=0,
                          map_num=0, map_layout_id=1, x=0, y=0, money=0, coins=0)
            if health.valid else None)


def runtime(**kwargs):
    source = Ending(**kwargs)
    regs = Registries.new()
    family = register(detectors=regs.detectors, builders=regs.builders,
                      executors=regs.executors, verifiers=regs.verifiers)
    perceiver = Perceiver(source, regs.detectors, regs.builders, run_id="credits")
    executor = Executor(source, regs.executors, regs.verifiers, perceiver, clock=lambda: 0)
    events = MemoryEventLog("credits")
    runner = Runner(executor=executor, perceiver=perceiver, events=events,
                    decider=FirstLegalDecider(), game_clear=family.game_clear_watch,
                    config=RunnerConfig(max_steps=1))
    return source, perceiver, executor, runner, events


def test_clear_credits_wait_reaches_intro_title_and_continue():
    source, perceiver, executor, runner, events = runtime()
    summary = runner.run()
    assert summary.status is RunStatus.MAX_STEPS
    assert summary.counters["actions_failed"] == 0
    assert summary.counters["actions_applied"] == 1
    assert not events.of_type(EventType.RUNTIME_PAUSED)
    assert not events.of_type(EventType.RUNTIME_BLOCKED)
    for scene, option in [(R.LOGO, R.OPT_SKIP_INTRO),
                          (R.TITLE_PRESS_START, R.OPT_PRESS_START),
                          (R.TITLE_CONTINUE, R.OPT_CONTINUE)]:
        frame = perceiver.perceive(decision_id=scene).frame
        assert frame.scene_id == scene
        assert option in frame.all_chooseable_ids()
        if option != R.OPT_CONTINUE:
            assert executor.execute(frame, option).status is ActionStatus.APPLIED
    assert source.buttons == ["start", "start"]


def test_long_credits_chunk_is_progress_without_failure_or_stall():
    _, _, _, runner, events = runtime(reset_at=100000)
    runner.config = RunnerConfig(max_steps=5, no_progress_limit=2)
    summary = runner.run()
    assert summary.status is RunStatus.MAX_STEPS
    assert summary.counters["actions_failed"] == 0
    assert not events.of_type(EventType.ACTION_FAILED)
    assert not events.of_type(EventType.PROGRESS_STUCK)


def test_frozen_credits_chunks_stop_counting_as_progress_after_the_cap():
    _, _, executor, runner, events = runtime(reset_at=10000000)
    executor.credits_wait_cap = 8000  # two 4064-frame chunks, then a real timeout
    runner.config = RunnerConfig(max_steps=6, no_progress_limit=10)
    runner.run()
    assert events.of_type(EventType.ACTION_FAILED)


@pytest.mark.parametrize(("clear", "previous", "pointer", "stuck"), [
    (True, R.CREDITS, 0, False), (False, R.CREDITS, 0, False),
    (True, "field.free", 0, False), (True, R.CREDITS, 4, False),
    (True, R.CREDITS, 0, True),
])
def test_reset_between_actions_requires_clear_credits_and_bounded_recovery(
    clear, previous, pointer, stuck,
):
    source, _, _, runner, events = runtime(clear=clear, pointer=pointer, stuck=stuck)
    runner.game_cleared, runner._entered = clear, previous
    source.stage = "reset"
    summary = runner.run()
    expected = clear and previous == R.CREDITS and pointer == 0 and not stuck
    assert (summary.status is RunStatus.MAX_STEPS) == expected
    assert bool(events.of_type(EventType.RUNTIME_BLOCKED)) != expected
    if not expected:
        assert summary.status is RunStatus.SAFE_PAUSE
        assert events.of_type(EventType.ESCALATION_REQUESTED)[0].details["error_code"] == (
            ErrorCode.E_SNAPSHOT_INVALID.value)
