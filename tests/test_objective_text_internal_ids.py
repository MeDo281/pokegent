"""Internal option ids in objective text: loud rejection on write, silent sanitising on load.

Live 2026-11-30: a coach rationale '... boulders (strength:2/3) ...' tripped the payload leak guard,
the agent decider failed on frame 1 of eight runs in a row. Invented data only.
"""

import json

from pokegent.goals.models import INTERNAL_ID_RE, Objective
from pokegent.goals.store import ObjectiveStore
from pokegent.options.models import _EDGE_KEY

BAD = "Two final summit boulders (strength:2/3) block the roost."


def _payload(rationale):
    return {
        "schema_version": "objective/1", "objective_id": "roost", "revision": 1, "kind": "hold",
        "target": {}, "rationale": rationale, "set_by": "agent",
    }  # fmt: skip


def test_pattern_matches_the_payload_guard():
    assert INTERNAL_ID_RE.pattern == _EDGE_KEY.pattern


def test_propose_rejects_an_internal_id_with_a_clear_reason(tmp_path):
    store = ObjectiveStore(tmp_path / "objective.json")
    result = store.propose(_payload(BAD))
    assert not result.accepted
    reason = result.reasons[0]
    assert reason.code == "internal_id_in_text" and "strength:2" in reason.detail
    assert store.current() is None


def test_propose_accepts_plain_words(tmp_path):
    store = ObjectiveStore(tmp_path / "objective.json")
    assert store.propose(_payload("Two final summit boulders block the roost.")).accepted


def test_loading_an_old_file_keeps_the_stored_text_but_never_shows_the_id(tmp_path):
    path = tmp_path / "objective.json"
    path.write_text(json.dumps(_payload(BAD)))
    current = ObjectiveStore(path).current()
    assert current is not None
    # The stored value is untouched (history equality on restart, 600-char limit)...
    assert current.rationale == BAD
    # ...but everything the player can read is clean.
    assert "strength:" not in current.summary()
    assert "strength:" not in current.safe_rationale()


def test_safe_rationale_never_breaks_the_stored_length_limit():
    long = "strength:2 " * 54  # 594 chars, valid as stored
    obj = Objective.model_validate(_payload(long))
    assert obj.rationale == long
    Objective.model_validate(obj.model_dump(mode="json"))
    assert "strength:" not in obj.safe_rationale()


def test_restart_with_a_legacy_accepted_history_entry_keeps_the_objective(tmp_path):
    """The stored text is never rewritten: a restart still matches its history entry (#476)."""
    path = tmp_path / "objective.json"
    store = ObjectiveStore(path)
    assert store.propose(_payload("Plain words for now.")).accepted
    legacy = BAD  # an older release accepted this text and logged it
    path.write_text(json.dumps(_payload(legacy)))
    history = path.with_name(path.name + ".history.jsonl")
    rows = [json.loads(line) for line in history.read_text().splitlines()]
    for row in rows:
        if isinstance(row.get("objective"), dict):
            row["objective"]["rationale"] = legacy
    history.write_text("".join(json.dumps(row) + "\n" for row in rows))

    reopened = ObjectiveStore(path).current()
    assert reopened is not None
    assert reopened.objective_id == "roost"
    assert "strength:" not in reopened.summary()
