"""A forbid list must never leave a menu with no legal exit (live RUN_CHURN 2026-12-01).

With forbid=["pc"] on a talk objective, the Celio PokeNet PC menu forbade every entry,
including "Log off", so the run escalated with no_legal_option three steps after every restart.
"""

from pokegent.options.models import Legality, Option, Risk
from pokegent.options.registry import BuilderRegistry


def _pc_entry(option_id: str, **facts) -> Option:
    return Option(
        id=option_id,
        label=option_id,
        description=option_id,
        legality=Legality.LEGAL,
        executor_ref="dialog.choose_entry",
        verb="CHOOSE_PC",
        facts={"menu": "pc_menu", **facts},
        risk=Risk.LOW,
    )


def test_forbidden_pc_menu_still_offers_log_off():
    bill = _pc_entry("pc:bill", menu_kind="storage")
    log_off = _pc_entry("pc:log_off", menu_kind="exit")
    cancel = _pc_entry("cancel_choice", menu_kind="exit")

    options = (bill, log_off, cancel)
    out = {o.id: BuilderRegistry._apply_forbidden(o, ("pc",)) for o in options}

    assert out["pc:bill"].legality is Legality.UNAVAILABLE
    assert out["pc:log_off"].legality is Legality.LEGAL
    assert out["cancel_choice"].legality is Legality.LEGAL
