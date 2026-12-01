"""Options that did nothing 3x in the same state sink to the end of the list (live-0443)."""

from pokegent.options.ineffective import sink_ineffective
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


def test_ineffective_face_options_move_last_and_stay_legal():
    options = (_option("face:E"), _option("face:N"), _option("surf:1:127"), _option("bike_on"))
    out = sink_ineffective(options, {"face:E": 3, "face:N": 4})

    assert [o.id for o in out] == ["surf:1:127", "bike_on", "face:E", "face:N"]
    assert all(o.legality is Legality.LEGAL for o in out)


def test_no_counts_keeps_the_original_order():
    options = (_option("a"), _option("b"))
    assert sink_ineffective(options, {}) == options
