# System One validation plan — issue #134

**Validate System One by scene, provider, identity, and latency.**

This is a bounded, evidence-producing validation plan plus a runnable probe harness.
It is **test-only**: it never changes Decider config, never starts/stops `jeff-serve`,
and never restarts `pokegent-live`. The PR is the evidence, not a live run.

## What is being validated

Jeff self-hosts the System One fast layer behind the Decider contract. The live hybrid
decider routes:

| scene | scene_id | provider route | `escalate_below_confidence` | why |
|---|---|---|---|---|
| field | `field.free` | **agent** (1.0) | `1.0` | every confidence ≤ 1.0 escalates → the agent owns field navigation |
| menu | `menu.start` | **Jeff** (fast layer) | `0.0` (live default) | kept on the fast layer |
| battle | `battle.action` | **Jeff** (fast layer) | `0.0` | kept on the fast layer |
| dialog | `dialog.message` | **Jeff** (fast layer) | `0.0` | kept on the fast layer |
| pc | `pc.storage` | **Jeff** (fast layer) | `0.0` | kept on the fast layer |
| shop | `shop.purchase` | **Jeff** (fast layer) | `0.0` | kept on the fast layer |

So the validation question per scene is: *does the provider the live config routes this
scene to actually answer, with the right identity, inside the latency budget?*

## Identity (pinned)

- **Base URL:** `http://<host>:19780` (live: `http://contentrooms1:19780`)
- **Endpoint:** `POST /v1/systemone` (custom systemone protocol — NOT `/v1/chat/completions`)
- **Request selector:** `SYSTEM1_REQUEST_MODEL=jeff-latest` (sent as JSON `model` in every POST)
- **`ALLOW_REMOTE=true`** (remote fast layer permitted)
- **Response identity (observed live):** `jeff-qwen3.5-0.8b`

**Request vs response model — the key finding.** `jeff-latest` is the *request selector*
sent in the POST body. The live config does **not** pin the *response* model, so Jeff
reports its actual weights: `jeff-qwen3.5-0.8b`. The probe therefore does **not**
strict-pin the response id; it asserts the response belongs to the `jeff-` fast-layer
family. That family prefix is the regression that separates Jeff (self-hosted fast layer)
from the base-model / Hermes fallback — a base-model answer would report a non-`jeff-` id.

## What a correct Jeff response looks like

A decider-shaped choice payload matching the scene's expectation:

```json
{
  "model": "jeff-qwen3.5-0.8b",
  "answers": {
    "<question>": {
      "type": "choice",
      "choice": "<one of the criteria sent>",
      "probabilities": {"<choice>": 1.0},
      "confidence": 0.9
    }
  }
}
```

The client (`HttpProvider` + `SyncDecider`) raises `InvalidResponse` if `choice` is not
one of the criteria, so a well-formed answer is already decider-shaped by construction.

## Per-scene probe contract

For **each** scene the probe sends ONE representative decision frame (two chooseable
options) through the real `HttpProvider` client and asserts:

1. **decider-shaped** — the answer is one of the options sent (else `InvalidResponse`).
2. **identity** — the response `model` starts with `jeff-` (the fast layer, not the base model).
3. **latency** — the round-trip is within the **1.0 s** budget
   (`decision.systemone.requested` → `decision.systemone.completed`).
4. **no `/v1/chat`** — the client only ever POSTs `/v1/systemone`; it never falls back to
   `/v1/chat/completions` (the base-model path).

For **jeff-routed** scenes (menu, battle, dialog, pc, shop) the probe additionally pins the
choice to the first option (the synthetic server always answers it). For the **agent-routed**
scene (field) it probes shape/identity/latency only — its real provider is the agent, so a
specific Jeff choice is not asserted.

## Latency budget

`1.0 s` per decision. Observed live (this run): **137–286 ms** across all six scenes —
comfortably inside budget.

## How to run

```bash
# CI-safe, no network (in-process synthetic /v1/systemone server):
python tools/systemone_validation_probe.py

# Probe the real endpoint:
python tools/systemone_validation_probe.py --live-url http://<host>:19780

# Machine-readable:
python tools/systemone_validation_probe.py --json
python tools/systemone_validation_probe.py --routing-table
```

Exit codes: `0` all pass · `1` one or more assertions failed · `2` configuration / unreachable.

## Evidence (observed)

**Synthetic (in-process):** 6/6 PASS, all `jeff-qwen3.5-0.8b`, no `/v1/chat`.

**Live `http://contentrooms1:19780`:** 6/6 PASS.

```
scene    route   status choice     model               latency_ms  note
field    agent   PASS   interact   jeff-qwen3.5-0.8b        285.6
menu     jeff    PASS   bag        jeff-qwen3.5-0.8b        137.8
battle   jeff    PASS   attack     jeff-qwen3.5-0.8b        156.9
dialog   jeff    PASS   advance    jeff-qwen3.5-0.8b        169.9
pc       jeff    PASS   deposit    jeff-qwen3.5-0.8b        177.3
shop     jeff    PASS   buy        jeff-qwen3.5-0.8b        175.7

6/6 scenes PASS, 0 failed  ->  exit 0
no /v1/chat: 6 request(s), all to /v1/systemone
```

## Conclusion

System One (Jeff fast layer) is validated by scene, provider, identity, and latency:

- **scene** — all six Decider scenes probed with one representative frame each.
- **provider** — jeff-routed scenes answer via Jeff; the field scene is agent-routed and
  probed for shape/identity/latency only (its provider is the agent, not Jeff).
- **identity** — every response reports the `jeff-` fast-layer family (`jeff-qwen3.5-0.8b`),
  never a base-model id; the request selector `jeff-latest` is sent but the response model
  is family-asserted, not exact-pinned.
- **latency** — 137–286 ms observed, inside the 1.0 s budget.
- **regression** — the client never touches `/v1/chat`; Jeff, not Hermes, serves the fast layer.
