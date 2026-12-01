"""Demote options that repeatedly did nothing in the exact same state."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from pokegent.options.models import Legality, Option

REASON = "did nothing {count} times in this exact state"


def demote_ineffective(options: Iterable[Option], counts: Mapping[str, int]) -> tuple[Option, ...]:
    """Mark options that did nothing repeatedly as unavailable, keeping at least one choice.

    Live 2026-12-01 (live-0442/0443): the decider picked ``face:E``/``face:N`` for eight
    decisions in a row on a shore strip, each time an advisory 'did nothing N times' note,
    until the run stopped on no-progress. A hint is not enough, so these options leave the
    chooseable set for this state. If nothing else is legal the options stay, because an empty
    frame would escalate with no_legal_option instead of retrying.
    """
    options = tuple(options)
    legal = [o for o in options if o.legality is Legality.LEGAL]
    stale = {o.id for o in legal if counts.get(o.id, 0) > 0}
    if not stale or len(stale) >= len(legal):
        return options
    out = []
    for option in options:
        if option.id not in stale:
            out.append(option)
            continue
        facts = dict(option.facts)
        facts["reason"] = REASON.format(count=counts[option.id])
        out.append(
            option.model_copy(
                update={
                    "legality": Legality.UNAVAILABLE,
                    "executor_ref": None,
                    "executor_args": {},
                    "postcondition_ref": None,
                    "verb": None,
                    "facts": facts,
                }
            )
        )
    return tuple(out)
