"""Ruby B5F interaction-launch: a set-hidden claimable collect NPC (gem-giver)
must still be talkable in place (A pressed), matching the builder/_find
claimable-collect exemption (3b26b46e/23baac2).

RED for the fix: on the old code this static gate refused any hidden_flag_set
object, so the zero-step talk approach aborted before the A-press. Now a local_id
in the proven claimable proof set is allowed through; any other hidden NPC is
still refused.
"""

from test_field_targets_hidden_flags import _object, _state

import pokegent.actions.field.macros as M
from pokegent.actions.field.targets import Approach, Target


def _claimable_target(local_id: int = 1) -> Target:
    return Target(
        option_id=f"talk:{local_id}",
        kind="npc",
        final="talk",
        label="talk",
        info={"local_id": local_id, "objective_target": True},
    )


def test_claimable_hidden_npc_is_still_valid_for_zero_step_approach():
    """The gem-giver is a set-hidden object by design (status=locked). A zero-step
    approach must still be valid so the A-press can fire in place."""
    npc = _object(1, role="npc", x=2, y=3, hidden_flag_id=99, hidden_flag_set=True)
    state = _state((npc,))
    approach = Approach(stand=(2, 4), face="N")  # NPC sits N of the stand tile
    target = _claimable_target(1)
    # The claimed collect proof makes the interaction valid despite hidden_flag_set.
    assert M.FieldMacros._interaction_still_valid(
        state, approach, target, claimable_collect_npcs=frozenset({1})
    )


def test_set_hidden_npc_outside_proof_still_refused():
    """Safety pin: a set-hidden NPC that is NOT in the claimable proof must stay
    refused (never loosens refusal for fight/unknown hidden NPCs)."""
    npc = _object(1, role="npc", x=2, y=3, hidden_flag_id=99, hidden_flag_set=True)
    state = _state((npc,))
    approach = Approach(stand=(2, 4), face="N")
    target = _claimable_target(1)
    assert not M.FieldMacros._interaction_still_valid(
        state, approach, target
    )


def test_visible_talk_npc_unaffected_by_new_param():
    """A normal (non-hidden) talk NPC stays valid — no regression from threading the
    default-empty claimable set."""
    npc = _object(2, role="npc", x=3, y=3, hidden_flag_set=False)
    state = _state((npc,))
    approach = Approach(stand=(3, 4), face="N")
    target = Target(
        option_id="talk:2",
        kind="npc",
        final="talk",
        label="talk",
        info={"local_id": 2, "objective_target": True},
    )
    assert M.FieldMacros._interaction_still_valid(state, approach, target)
    assert M.FieldMacros._interaction_still_valid(
        state, approach, target, claimable_collect_npcs=frozenset({2})
    )
