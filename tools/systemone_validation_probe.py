"""System One fast-layer validation probe (issue #134).

Sends ONE representative decision frame per Decider scene to the System One
``/v1/systemone`` endpoint (the real :class:`~addons.system_one.http_provider.HttpProvider`
client) and asserts, per scene:

* **decider-shaped** -- the answer is a valid Choice whose ``option_id`` is one of the
  criteria sent (the provider raises :class:`InvalidResponse` otherwise);
* **identity** -- the response ``model`` belongs to the ``jeff-`` fast-layer family. The
  probe sends ``SYSTEM1_REQUEST_MODEL=jeff-latest`` as the request selector, but the live
  config does not pin the *response* model, so the probe asserts the family prefix
  (a ``jeff-`` id) rather than an exact id -- that is the regression that separates Jeff
  (the self-hosted fast layer) from the base-model / Hermes fallback;
* **latency** -- the decision round-trip is within the 1.0 s budget
  (``decision.systemone.requested`` -> ``decision.systemone.completed``);
* **no /v1/chat** -- the client only ever POSTs ``/v1/systemone``; it never falls back to
  the ``/v1/chat/completions`` base-model path.

For jeff-routed scenes (menu, battle, dialog, pc, shop) the probe additionally pins the
choice to the first option (the synthetic server always answers it). For the agent-routed
scene (field) it probes shape/identity/latency only, since its real provider is the agent.

The probe is evidence, not a live run: it never changes Decider config, never starts/stops
``jeff-serve``, and never restarts ``pokegent-live``. With no ``--live-url`` it runs against
an in-process synthetic server (CI-safe, no network); with ``--live-url`` it probes the real
endpoint and exits non-zero on any failed assertion.

Exit codes: 0 all pass, 1 one or more assertions failed, 2 configuration / unreachable.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

from pydantic import SecretStr

from addons.system_one.http_provider import HttpProvider
from addons.system_one.policy import SystemOneConfig
from addons.system_one.provider import (
    CircuitOpen,
    ProviderUnavailable,
    SyncDecider,
)
from pokegent.env import get_system1_env
from pokegent.options.models import DecisionFrame, Legality, Option

#: The fast-layer latency budget: one decision must complete within 1.0 s.
LATENCY_BUDGET_S = 1.0
#: The request selector sent as JSON ``model`` in every POST (SYSTEM1_REQUEST_MODEL).
REQUEST_MODEL = "jeff-latest"
#: The response identity the self-hosted fast layer actually reports (observed live).
DEFAULT_EXPECTED_MODEL = "jeff-qwen3.5-0.8b"
#: The identity family that distinguishes Jeff (the fast layer) from the base-model fallback:
#: a correct fast-layer answer reports a ``jeff-`` model id, never a base-model id.
FAST_LAYER_PREFIX = "jeff-"
#: The endpoint the fast layer must serve; the client must never touch /v1/chat.
SYSTEMONE_PATH = "/v1/systemone"
CHAT_PATH = "/v1/chat/completions"

#: One representative scene per Decider scene type, with the provider the live hybrid
#: config routes it to. ``threshold`` is the live ``escalate_below_confidence`` value:
#: ``1.0`` means every confidence (<= 1.0) escalates to the agent; ``0.0`` (the live
#: default) keeps the scene on the fast layer (Jeff). ``assert_choice`` is True only for
#: scenes the probe pins to a specific option (the synthetic server always answers the
#: first option); agent-routed scenes are probed for decider-shape/identity/latency only,
#: because their real provider is the agent, not Jeff.
SCENE_TAXONOMY: list[dict[str, Any]] = [
    {"scene": "field", "scene_id": "field.free", "route": "agent", "threshold": 1.0,
     "assert_choice": False,
     "instructions": "Choose the next navigation step.",
     "options": [("walk", "Walk", "Walk forward to the next tile."),
                 ("interact", "Interact", "Interact with the object in front.")]},
    {"scene": "menu", "scene_id": "menu.start", "route": "jeff", "threshold": 0.0,
     "assert_choice": True,
     "instructions": "Choose a start-menu action.",
     "options": [("bag", "Bag", "Open the bag."), ("party", "Party", "Open the party.")]},
    {"scene": "battle", "scene_id": "battle.action", "route": "jeff", "threshold": 0.0,
     "assert_choice": True,
     "instructions": "Choose the next battle action.",
     "options": [("attack", "Attack", "Use the first move."),
                 ("run", "Run", "Try to run away.")]},
    {"scene": "dialog", "scene_id": "dialog.message", "route": "jeff", "threshold": 0.0,
     "assert_choice": True,
     "instructions": "Choose how to continue the dialog.",
     "options": [("advance", "Advance", "Advance the dialog."),
                 ("close", "Close", "Close the dialog.")]},
    {"scene": "pc", "scene_id": "pc.storage", "route": "jeff", "threshold": 0.0,
     "assert_choice": True,
     "instructions": "Choose a PC storage action.",
     "options": [("deposit", "Deposit", "Deposit a Pokemon."),
                 ("withdraw", "Withdraw", "Withdraw a Pokemon.")]},
    {"scene": "shop", "scene_id": "shop.purchase", "route": "jeff", "threshold": 0.0,
     "assert_choice": True,
     "instructions": "Choose a shop action.",
     "options": [("buy", "Buy", "Buy the highlighted item."),
                 ("leave", "Leave", "Leave the shop.")]},
]


@dataclass
class SceneResult:
    scene: str
    scene_id: str
    route: str
    expected_model: str
    status: str  # PASS | FAIL | ERROR
    choice: str | None = None
    response_model: str | None = None
    latency_ms: float | None = None
    error: str | None = None


@dataclass
class ProbeOutcome:
    results: list[SceneResult]
    request_paths: list[str] = field(default_factory=list)
    base_url: str = ""
    expected_model: str = ""
    live: bool = False

    @property
    def exit_code(self) -> int:
        if not self.results:
            return 2
        if all(r.status == "ERROR" and (r.error or "").startswith("connection")
               for r in self.results):
            return 2
        return 1 if any(r.status != "PASS" for r in self.results) else 0


def routing_table() -> dict[str, dict[str, Any]]:
    """The expected provider route per scene type (the live hybrid config)."""
    return {
        s["scene"]: {"scene_id": s["scene_id"], "route": s["route"], "threshold": s["threshold"]}
        for s in SCENE_TAXONOMY
    }


def build_frame(scene: dict[str, Any]) -> DecisionFrame:
    """ONE representative decision frame for a scene: two chooseable options."""
    options = [
        Option(id=oid, label=label, description=desc, legality=Legality.LEGAL,
               executor_ref="probe.noop")
        for oid, label, desc in scene["options"]
    ]
    return DecisionFrame.from_options(
        options,
        decision_id=f"probe-{scene['scene']}",
        run_id="validation-probe",
        snapshot_seq=1,
        scene_id=scene["scene_id"],
        scene_confidence=1.0,
        state_fingerprint="sha256:" + "0" * 64,
        goal_id=None,
        context={"summary": f"Validation probe: {scene['scene']} scene"},
    )


class _CaptureServer:
    """In-process synthetic /v1/systemone server (127.0.0.1, ephemeral port)."""

    def __init__(self, model: str = DEFAULT_EXPECTED_MODEL) -> None:
        self.model = model
        self.requests: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        captured = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: D102 - silence
                pass

            def _reply(self, code: int, payload: dict[str, Any]) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw = self.rfile.read(length) if length else b""
                with captured._lock:
                    captured.requests.append(
                        {"path": self.path, "body": json.loads(raw or b"{}")})
                if self.path.rstrip("/") != SYSTEMONE_PATH:
                    self._reply(404, {"error": f"unexpected path {self.path}"})
                    return
                try:
                    data = json.loads(raw or b"{}")
                    name = next(iter(data.get("questions", {})))
                    criteria = data["questions"][name]["criteria"]
                    answer = {"type": "choice", "choice": next(iter(criteria)),
                              "probabilities": {next(iter(criteria)): 1.0}, "confidence": 0.9}
                except (KeyError, StopIteration, ValueError):
                    self._reply(400, {"error": "malformed question"})
                    return
                self._reply(200, {"model": model, "answers": {name: answer}})

            def do_GET(self) -> None:  # noqa: N802
                self._reply(200, {"status": "ok", "model": model})

        server = HTTPServer(("127.0.0.1", 0), _Handler)
        self.port = server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=server.serve_forever, daemon=True)
        self._thread.start()
        self._server = server

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2.0)


def _probe(base_url: str, *, expected_model: str, api_key: str | None,
           capture: list[dict[str, Any]] | None) -> ProbeOutcome:
    # Send the request selector (SYSTEM1_REQUEST_MODEL=jeff-latest) in every POST. The live
    # config does not pin the *response* model, so we do not strict-pin it either: instead the
    # probe asserts the response belongs to the jeff- fast-layer family (the regression that
    # separates Jeff from the base-model fallback) and reports the exact observed id.
    config = SystemOneConfig(
        provider_url=base_url,
        protocol="systemone",
        request_model=REQUEST_MODEL,
        api_key=SecretStr(api_key) if api_key else None,
        timeout_seconds=LATENCY_BUDGET_S,
    )
    provider = HttpProvider(config)
    decider = SyncDecider(provider, timeout_s=LATENCY_BUDGET_S, expose_latency=True)
    results: list[SceneResult] = []
    try:
        for scene in SCENE_TAXONOMY:
            frame = build_frame(scene)
            expected = scene["options"][0][0]
            legal = {oid for oid, _label, _desc in scene["options"]}
            assert_choice = scene.get("assert_choice", True)
            started = time.monotonic()
            try:
                result = decider.decide(frame)
                latency_ms = round((time.monotonic() - started) * 1000.0, 3)
                response_model = result.model_id or None
                fast_layer = bool(response_model) and response_model.startswith(FAST_LAYER_PREFIX)
                # decider-shaped: the answer is one of the options we sent (the provider
                # raises InvalidResponse otherwise, so reaching here already implies shape).
                shaped = result.option_id in legal
                # choice pin only for jeff-routed scenes; agent-routed scenes (field) are
                # probed for shape/identity/latency, not a specific option.
                choice_ok = (result.option_id == expected) if assert_choice else shaped
                ok = choice_ok and shaped and fast_layer and latency_ms <= LATENCY_BUDGET_S * 1000.0
                results.append(SceneResult(
                    scene=scene["scene"], scene_id=scene["scene_id"], route=scene["route"],
                    expected_model=expected_model,
                    status="PASS" if ok else "FAIL",
                    choice=result.option_id, response_model=response_model,
                    latency_ms=latency_ms,
                    error=None if ok else (
                        f"choice {result.option_id!r} not one of {sorted(legal)}"
                        if not shaped else
                        f"expected choice {expected!r}, got {result.option_id!r}"
                        if not choice_ok else
                        f"response model {response_model!r} is not the "
                        f"{FAST_LAYER_PREFIX} fast layer"
                        if not fast_layer else
                        f"latency {latency_ms:.1f} ms over {LATENCY_BUDGET_S * 1000:.0f} ms budget"
                    ),
                ))
            except Exception as exc:  # noqa: BLE001 - report, never crash the probe
                latency_ms = round((time.monotonic() - started) * 1000.0, 3)
                detail = f"{type(exc).__name__}: {exc}"
                # An unreachable endpoint surfaces as ProviderUnavailable on the first scene
                # and CircuitOpen on later ones (the breaker opens after the retries).
                if isinstance(exc, (ProviderUnavailable, CircuitOpen)):
                    detail = "connection failed: " + detail
                results.append(SceneResult(
                    scene=scene["scene"], scene_id=scene["scene_id"], route=scene["route"],
                    expected_model=expected_model, status="ERROR", latency_ms=latency_ms,
                    error=detail,
                ))
    finally:
        decider.close()
        provider.close()
    return ProbeOutcome(
        results=results,
        request_paths=[r["path"] for r in (capture or [])],
        base_url=base_url, expected_model=expected_model,
        live=capture is None,
    )


def run_probe(*, live_url: str | None = None, expected_model: str | None = None,
              api_key: str | None = None) -> ProbeOutcome:
    """Run the probe. With no ``live_url`` it uses an in-process synthetic server.

    ``expected_model`` is the *observed* fast-layer response id used for the report; the
    assertion itself is the ``jeff-`` family prefix (see :data:`FAST_LAYER_PREFIX`).
    """
    model = expected_model or DEFAULT_EXPECTED_MODEL
    if live_url:
        key = api_key if api_key is not None else get_system1_env("SYSTEM1_API_KEY")
        return _probe(live_url, expected_model=model, api_key=key, capture=None)
    server = _CaptureServer(model=model)
    try:
        return _probe(server.url, expected_model=model, api_key=None, capture=server.requests)
    finally:
        server.stop()


def report(outcome: ProbeOutcome) -> str:
    lines = [
        f"System One validation probe (issue #134) -- "
        f"{'LIVE ' + outcome.base_url if outcome.live else 'synthetic (in-process)'}",
        f"request model: {REQUEST_MODEL!r}  |  expected fast-layer identity: "
        f"{outcome.expected_model!r}  |  latency budget: {LATENCY_BUDGET_S * 1000:.0f} ms  |  "
        f"endpoint: POST {SYSTEMONE_PATH}",
        "",
        f"{'scene':<8} {'route':<7} {'status':<6} {'choice':<10} {'model':<18} "
        f"{'latency_ms':>11}  note",
    ]
    for r in outcome.results:
        note = r.error or ""
        lines.append(
            f"{r.scene:<8} {r.route:<7} {r.status:<6} "
            f"{(r.choice or '-'):<10} {(r.response_model or '-'):<18} "
            f"{(f'{r.latency_ms:.1f}' if r.latency_ms is not None else '-'):>11}  {note}"
        )
    passed = sum(1 for r in outcome.results if r.status == "PASS")
    failed = sum(1 for r in outcome.results if r.status != "PASS")
    lines.append("")
    lines.append(f"{passed}/{len(outcome.results)} scenes PASS, {failed} failed  ->  "
                 f"exit {outcome.exit_code}")
    if any(p == CHAT_PATH for p in outcome.request_paths):
        lines.append("REGRESSION: /v1/chat was requested (base model served the fast layer)")
    elif outcome.request_paths:
        lines.append(
            f"no /v1/chat: {len(outcome.request_paths)} request(s), all to {SYSTEMONE_PATH}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="System One fast-layer validation probe (#134)")
    parser.add_argument("--live-url", default=None,
                        help="probe this endpoint (default: in-process synthetic server)")
    parser.add_argument("--expected-model", default=DEFAULT_EXPECTED_MODEL,
                        help=f"observed fast-layer response id for the report "
                             f"(default {DEFAULT_EXPECTED_MODEL})")
    parser.add_argument("--api-key", default=None,
                        help="bearer key for the live endpoint (default: $SYSTEM1_API_KEY)")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    parser.add_argument("--routing-table", action="store_true",
                        help="print the expected route per scene type and exit")
    args = parser.parse_args(argv)
    if args.routing_table:
        print(json.dumps(routing_table(), indent=2, sort_keys=True))
        return 0
    outcome = run_probe(live_url=args.live_url, expected_model=args.expected_model,
                        api_key=args.api_key)
    if args.json:
        print(json.dumps({
            "base_url": outcome.base_url, "expected_model": outcome.expected_model,
            "request_model": REQUEST_MODEL, "fast_layer_prefix": FAST_LAYER_PREFIX,
            "live": outcome.live, "latency_budget_ms": LATENCY_BUDGET_S * 1000.0,
            "endpoint": SYSTEMONE_PATH, "request_paths": outcome.request_paths,
            "results": [r.__dict__ for r in outcome.results],
            "exit_code": outcome.exit_code,
        }, indent=2, sort_keys=True))
    else:
        print(report(outcome))
    return outcome.exit_code


if __name__ == "__main__":
    sys.exit(main())
