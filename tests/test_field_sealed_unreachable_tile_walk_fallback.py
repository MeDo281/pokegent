"""A sealed same-map collect target must still surface adjacent walk/move options.

Regression for the live Mt Ember Ruby Path B5F blocker (collect item 373 at tile
(7,7), kind=npc, status=locked, spawned_by=null): the ``field.free`` frame offered
NO walk/move option because ``blocked_route`` was a self-map dead end.  The field
builder kept the unreachable same-map target tile in ``_objective_tiles``, so the
ordinary goal-less local-walk fallback never fired, and ``enumerate_targets`` could
not plan to the sealed tile -- the player was left with zero adjacent walk tiles.

The sealed floor (5x5 walkable, collect target outside the floor) must still emit
adjacent walk/tile options so the player can approach the sealed tile.
"""

from test_field_targets_hidden_flags import _state as _base_state
from test_probe_primitives import snapshot

from pokegent.actions.field.builder import FieldBuilder
from pokegent.goals.models import Objective
from pokegent.goals.validate import ResolvedObjective, ResolvedTarget
from pokegent.options.registry import BuildContext
from pokegent.state.scenes import SceneResult

# Live Mt Ember Ruby Path B5F: collect item 373 gift at tile (7,7).
ITEM = 373
MAP_KEY = (1, 102)
TILE = (7, 7)


def _sealed_state():
    """B5F-like sealed frame: 5x5 walkable floor, collect target OUTSIDE the floor."""
    state = _base_state(())
    return state.model_copy(update={
        "identity": state.identity.model_copy(
            update={"group": MAP_KEY[0], "number": MAP_KEY[1],
                    "name": "Mt Ember Ruby Path B5F"}
        ),
    })


def _objective():
    return ResolvedObjective(
        objective=Objective(objective_id="collect_mtember_rubypath_b5f",
                            revision=1, kind="collect"),
        target=ResolvedTarget(group=MAP_KEY[0], number=MAP_KEY[1],
                              x=TILE[0], y=TILE[1], item=ITEM),
        probes=(),
    )


def _walk_tile_count(draft) -> int:
    """Count emitted adjacent walk/tile movement options."""
    return sum(
        1 for option in draft.options
        if option.chooseable and option.id.startswith("tile:")
        and option.executor_ref == "field.walk_to"
    )


def test_sealed_unreachable_tile_still_emits_adjacent_walk_options():
    builder = FieldBuilder(field_menu=False,
                           objectives=lambda _goal: _objective())
    draft = builder.build(BuildContext(
        snapshot=snapshot().model_copy(update={"map": _sealed_state()}),
        scene=SceneResult(scene_id="field.free", confidence=1, detector="synthetic"),
        goal_id="collect_mtember_rubypath_b5f",
    ))

    # The objective target tile (7,7) sits outside the 5x5 walkable floor, so the
    # planner cannot route to it (self-map dead end).  The player must still get
    # adjacent walk/move options to approach the sealed tile and trigger the collect.
    assert _walk_tile_count(draft) > 0
