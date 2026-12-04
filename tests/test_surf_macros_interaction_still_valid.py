"""Surf is a field macro too: _interaction_still_valid must accept the
claimable_collect_npcs keyword that FieldMacros._at_interaction_boundary now
threads through (cls-dispatch). f43c74d added the keyword to the base method but
the SurfMacros override kept the old 3-arg signature, so every surf route step
crashed with
  TypeError: SurfMacros._interaction_still_valid() got an unexpected keyword
  argument 'claimable_collect_npcs'
RED for this fix: on the old code calling it with the keyword raises TypeError.
"""

from test_field_targets_hidden_flags import _object, _state

import pokegent.actions.field.macros as M
from pokegent.actions.field.surf.macros import SurfMacros
from pokegent.actions.field.targets import Approach, Target


def _talk_target(local_id: int = 2) -> Target:
    return Target(
        option_id=f"talk:{local_id}",
        kind="npc",
        final="talk",
        label="talk",
        info={"local_id": local_id, "objective_target": True},
    )


def test_surf_macros_interaction_still_valid_accepts_claimable_collect_npcs():
    """SurfMacros must mirror the base signature so the cls-dispatched
    _at_interaction_boundary check does not crash on a surf route step."""
    npc = _object(2, role="npc", x=3, y=3, hidden_flag_set=False)
    state = _state((npc,))
    approach = Approach(stand=(3, 4), face="N")
    target = _talk_target(2)
    # Non-surf kind falls through to the base FieldMacros path; it must accept
    # the claimable_collect_npcs keyword without raising.
    assert SurfMacros._interaction_still_valid(
        state, approach, target, claimable_collect_npcs=frozenset({2})
    )
    assert M.FieldMacros._interaction_still_valid(
        state, approach, target, claimable_collect_npcs=frozenset({2})
    )
