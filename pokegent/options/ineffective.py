"""Move options that repeatedly did nothing in the exact same state to the end of the list."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from pokegent.options.models import Option


def sink_ineffective(options: Iterable[Option], counts: Mapping[str, int]) -> tuple[Option, ...]:
    """Stable-partition options so those that did nothing repeatedly come last.

    Live 2026-12-01 (live-0442/0443): the decider picked ``face:E``/``face:N`` for eight
    decisions in a row on a shore strip, each time with an advisory 'did nothing N times'
    note, until the run stopped on no-progress. Options stay legal (the stuck-review flow
    may still re-apply one); they only stop leading the list the player reads.
    """
    options = tuple(options)
    fresh = tuple(o for o in options if counts.get(o.id, 0) <= 0)
    stale = tuple(o for o in options if counts.get(o.id, 0) > 0)
    return fresh + stale
