"""Options that did nothing 3x in the same state leave the chooseable set (live-0443)."""

from pokegent.options.ineffective import demote_ineffective
from pokegent.options.models import Legality, Option, Risk


def _option(option_id: str) -> Option:
    return Option(
        id=option_id,
        label=option_id,
        description=option_id,
        legality=Legality.LEGAL,
        executor_ref="field.face",
        verb="FACE",
        facts={},
        risk=Risk.LOW,
    )


def test_ineffective_face_options_are_demoted_but_surf_stays():
    options = (_option("surf:1:127"), _option("face:E"), _option("face:N"))
    out = {o.id: o for o in demote_ineffective(options, {"face:E": 3, "face:N": 3})}

    assert out["surf:1:127"].legality is Legality.LEGAL
    assert out["face:E"].legality is Legality.UNAVAILABLE
    assert out["face:N"].legality is Legality.UNAVAILABLE
    assert "did nothing 3 times" in out["face:E"].facts["reason"]


def test_frame_never_loses_its_last_legal_options():
    options = (_option("face:E"), _option("face:N"))
    out = demote_ineffective(options, {"face:E": 3, "face:N": 3})

    assert all(o.legality is Legality.LEGAL for o in out)
