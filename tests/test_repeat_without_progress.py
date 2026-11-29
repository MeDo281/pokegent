"""Synthetic repeats are advisory facts, independent of position and legality."""
import threading
from collections import Counter
from types import SimpleNamespace as N

import pytest
from test_team_review_fact import _ctx, _frame

from addons.system_one.questions import QuestionLimits, plan_decision
from pokegent.actions.field.builder import FieldBuilder
from pokegent.loop import Runner
from pokegent.options.models import to_system_one_payload
from pokegent.pipeline import Perception, PerceptionKind
from pokegent.recovery import ProgressMonitor, semantic_progress_signature
from pokegent.server import ExternalDecider
from pokegent.state.briefing import trim_briefing


def _feed(monitor, sequence, *, progressing=None):
    for i, oid in enumerate(sequence):
        snap = N(player=N(x=i, y=0), party=[{"hp": i if progressing == "hp" else 30}],
                 bag=[i if progressing == "bag" else 1], flags={})
        monitor.observe(semantic_progress_signature(snap), now=i, iteration=i)
        fact = monitor.repeat_fact(snap, {"revision": 1})
        if progressing:
            assert fact is None
        if Runner._progress_tracks_scene(
                "dialog.text" if oid in {"wait_for_text", "close_dialog"} else "field.free"):
            monitor.note_decision(verified=True, option_id=oid, repeat_eligible=True)
    return monitor.repeat_fact(snap, {"revision": 1})


def test_live_0358_field_cycle_fires_with_bounded_counts_and_goal_reset():
    monitor = ProgressMonitor(1000, now=0)
    sequence = ("bike_off open_start start:exit tile:32:17 bike_on talk:3 "
                "wait_for_text close_dialog").split()
    sequence += "bike_off tile:32:17 bike_on talk:3 wait_for_text close_dialog".split() * 12
    counts = Counter([oid for oid in sequence
                      if oid not in {"wait_for_text", "close_dialog"}][-24:])
    assert all(counts[oid] == 6 for oid in ("bike_off", "tile:32:17", "bike_on", "talk:3"))
    fact = _feed(monitor, sequence)
    assert fact["decisions"] == 24
    assert fact["options"] == {"bike_off": 6, "bike_on": 6, "talk:3": 6}
    snap = N(player=N(x=999, y=0), party=[{"hp": 30}], bag=[1], flags={})
    assert monitor.repeat_fact(snap, {"revision": 1}) is not None
    assert monitor.repeat_fact(snap, {"revision": 2}) is None
    for _ in range(4):
        monitor.note_decision(verified=False, option_id="talk:3", repeat_eligible=True)
    assert monitor.repeat_fact(snap, {"revision": 2}) is not None
    snap.flags = {"new_flag": True}
    assert monitor.repeat_fact(snap, {"revision": 2}) is None


@pytest.mark.parametrize("progressing", ["hp", "bag"])
def test_durable_progress_never_triggers(progressing):
    assert _feed(ProgressMonitor(1000, now=0), ["talk:3"] * 40,
                 progressing=progressing) is None


def test_two_count_repeats_do_not_trigger():
    assert _feed(ProgressMonitor(1000, now=0), ["bike_off", "talk:3"] * 2) is None


def test_runner_fact_reaches_payload_and_external_briefing_without_changing_choices():
    ctx = _ctx()
    before = _frame(FieldBuilder().build(ctx))
    runner = Runner.__new__(Runner)
    runner._progress = ProgressMonitor(1000, now=0)
    runner.objectives = None
    runner._progress.repeat_fact(ctx.snapshot, {})
    for _ in range(4):
        runner._progress.note_decision(verified=True, option_id="talk:3", repeat_eligible=True)
    runner._decision_seq = 0
    runner._previous = None
    runner._recent_failed = runner._warp_blocks = runner._dialog_blocks = ()
    runner._alternating_hold = (None, 0)
    runner.perceiver = N(perceive=lambda *args: Perception(
        PerceptionKind.READY, ctx.snapshot, ctx.scene, frame=before))
    after = runner._perceive().frame
    assert "repeat_without_progress" not in before.context
    assert before.options == after.options
    assert before.state_fingerprint == after.state_fingerprint
    with pytest.raises(TypeError):
        after.context["x"] = 1  # the copy keeps the frame context immutable
    with pytest.raises(TypeError):
        after.context["repeat_without_progress"]["options"]["talk:3"] = 0
    fact = to_system_one_payload(after)["state"]["repeat_without_progress"]
    assert fact["options"] == {"talk:3": 4}
    noisy = after.model_copy(update={"context": {**after.context, "noise": "x " * 12000}})
    assert plan_decision(noisy, QuestionLimits(max_state_tokens=1200)).state[
        "repeat_without_progress"] == fact
    external = ExternalDecider.__new__(ExternalDecider)
    external._objective_store = None
    external._condition = threading.Condition()
    external._briefing = {}
    external.update_briefing(N(party=(), bag=()), frame=after)
    assert external._briefing["repeat_without_progress"] == fact
    assert trim_briefing({"repeat_without_progress": fact, "events": ["x" * 5000]},
                         max_bytes=1200)["repeat_without_progress"] == fact

