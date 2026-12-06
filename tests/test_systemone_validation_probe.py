"""System One fast-layer validation probe tests (issue #134).

CI-safe (no network): the probe runs against an in-process synthetic ``/v1/systemone``
server. These tests assert the probe's contract -- decider-shaped answer, identity
(the ``jeff-`` fast-layer family, not the base-model fallback), latency budget, and that
the client never touches ``/v1/chat`` -- plus the expected provider route per scene type.
"""

import contextlib
import io
import json

from tools.systemone_validation_probe import (
    CHAT_PATH,
    FAST_LAYER_PREFIX,
    LATENCY_BUDGET_S,
    REQUEST_MODEL,
    SCENE_TAXONOMY,
    SYSTEMONE_PATH,
    build_frame,
    main,
    report,
    routing_table,
    run_probe,
)


def test_synthetic_probe_all_scenes_pass():
    outcome = run_probe()
    assert outcome.live is False
    assert len(outcome.results) == len(SCENE_TAXONOMY)
    assert all(r.status == "PASS" for r in outcome.results)
    assert outcome.exit_code == 0


def test_synthetic_probe_no_chat_and_only_systemone():
    outcome = run_probe()
    assert outcome.request_paths, "expected captured requests"
    assert all(p == SYSTEMONE_PATH for p in outcome.request_paths)
    assert CHAT_PATH not in outcome.request_paths


def test_synthetic_probe_identity_and_latency():
    outcome = run_probe()
    for r in outcome.results:
        # The response identity must be the jeff- fast layer, never a base-model id.
        assert r.response_model is not None
        assert r.response_model.startswith(FAST_LAYER_PREFIX), \
            f"{r.scene}: identity {r.response_model!r}"
        assert r.latency_ms is not None
        assert r.latency_ms <= LATENCY_BUDGET_S * 1000.0, f"{r.scene}: {r.latency_ms} ms"
        assert r.choice is not None


def test_request_model_is_sent_not_pinned():
    """The probe sends jeff-latest as the request selector; the response family is asserted,
    not exact-pinned, so a weights revision (jeff-*) still validates."""
    outcome = run_probe()
    assert outcome.expected_model.startswith(FAST_LAYER_PREFIX)
    assert REQUEST_MODEL == "jeff-latest"
    assert all(r.status == "PASS" for r in outcome.results)


def test_routing_table_matches_live_hybrid():
    table = routing_table()
    assert table["field"]["route"] == "agent"
    assert table["field"]["threshold"] == 1.0
    for scene in ("menu", "battle", "dialog", "pc", "shop"):
        assert table[scene]["route"] == "jeff"
        assert table[scene]["threshold"] == 0.0


def test_build_frame_is_decider_shaped():
    scene = next(s for s in SCENE_TAXONOMY if s["scene"] == "battle")
    frame = build_frame(scene)
    assert frame.scene_id == "battle.action"
    assert frame.chooseable_ids() == ("attack", "run")
    assert len(frame.chooseable()) == 2


def test_report_mentions_no_chat():
    outcome = run_probe()
    text = report(outcome)
    assert "no /v1/chat" in text
    assert "REGRESSION" not in text


def test_main_routing_table_json():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(["--routing-table"])
    assert code == 0
    data = json.loads(buf.getvalue())
    assert data["battle"]["route"] == "jeff"
    assert data["field"]["route"] == "agent"


def test_main_synthetic_json_exit_zero():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(["--json"])
    assert code == 0
    data = json.loads(buf.getvalue())
    assert data["exit_code"] == 0
    assert data["endpoint"] == SYSTEMONE_PATH
    assert data["request_model"] == "jeff-latest"
    assert data["fast_layer_prefix"] == FAST_LAYER_PREFIX
    assert all(r["status"] == "PASS" for r in data["results"])


def test_live_unreachable_exits_2():
    """A live URL that cannot be reached must exit 2 (configuration/unreachable)."""
    outcome = run_probe(live_url="http://127.0.0.1:1")
    assert outcome.exit_code == 2
    assert all(r.status == "ERROR" for r in outcome.results)
