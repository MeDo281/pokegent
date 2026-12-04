"""issue #491: the party-action field-move entry for Strength (move 70) must not be
executable.

The party menu's ``party_action:field_move:70`` entry is executed by the DETERMINISTIC
:func:`~pokegent.actions.menu.start_party.macros.select` selector, which only owns the
menu surface.  Confirming it closes the party menu and drops into the overworld/boulder
interaction (and on the first use, the "Would you like to use STRENGTH?" prompt) that the
selector cannot settle, so its post-step busy-wait burns to ``E_WAIT_TIMEOUT_FRAMES``
``'game stayed busy after a step'`` (live-0433, 1848 frames).

Strength boulders are owned by the field family: ``strength:<id>`` (walk to the boulder and
arm it) and ``boulder_plan:<map>:<goal>`` (arm then push, verifying every push) are offered
from ``field.free``.  So on the party-action surface the Strength field-move option must be
UNAVAILABLE with an actionable reason; the supported Strength route stays on the field
frame.
"""

from types import SimpleNamespace as NS

from pokegent.actions._exec.contracts import MenuEntry
from pokegent.actions.menu.start_party.builder import StartPartyBuilder
from pokegent.options.models import Legality

STRENGTH = 70


def _option(move):
    identity = NS(identity_verified=True, map_type=8, cave=0, allow_escaping=True)
    state = NS(identity=identity, flash_level=0)
    ctx = NS(snapshot=NS(map=state, flags=None), objective=None)
    entry = MenuEntry(stable_key=f"party_action:field_move:{move}", label="Field move")
    return StartPartyBuilder()._option(ctx, "party.action", entry, None, None)


def test_strength_party_action_option_is_not_executable():
    """The party-action Strength entry must resolve to the boulder route, never a busy hang."""
    option = _option(STRENGTH)
    assert option.legality is Legality.UNAVAILABLE
    assert option.executor_ref is None  # cannot be chosen: nothing can settle the overworld effect
    assert "boulder" in option.facts["reason"]
