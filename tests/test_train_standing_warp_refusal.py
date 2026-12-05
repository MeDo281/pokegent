"""WARP_PINGPONG regression: a door-in/out warp must not serve a standing train objective.

Recurring nav smell (12/02-12/04, One Island): with an ACTIVE standing/same-map train
objective, the field planner kept offering the door warp back OUT (and the return warp back
IN) as competing "advance" choices -- e.g. 4 of the last 12 choices were
``['warp:32:0:0', 'warp:3:12:0']`` (in-and-out, no progress).  The objective's success probe
needs a level/map-progress gain, so stepping through the door must NOT be ranked as an equal
advance move.

The authoritative serving rule is asserted here, never re-broadened:

* a nameless/same-map standing train objective is served by the committed on-map training
  run (grass), and ONLY by that run;
* a door warp to a DIFFERENT map is a different-map transit and must REFUSE (``serves_goal is
  False``), exactly like the different-map grass case -- in/out door churn does not train.

Before the fix, a door warp under a nameless standing train objective returned ``None``
(unjudged), so the builder left it without a ``serves_goal`` fact and ranking offered it as
an equal state-changing move next to the serving run.
"""

import pytest

from pokegent.goals.models import Objective, Target
from pokegent.goals.validate import ResolvedObjective, ResolvedTarget
from pokegent.navigation.routing import MapGraph
from pokegent.navigation.serving import serves_goal

# Player stands indoors (building interior, map 3,25 like a Pokemon Center 1F).  The door
# OUT leads to the town (3,7); the town has a door BACK IN to the building.  Neither transit
# is a training run, and the building has no grass.
BUILDING = (3, 25)
TOWN = (3, 7)
GRID = MapGraph({BUILDING: frozenset({TOWN}), TOWN: frozenset({BUILDING, (4, 5)})})

GRASS_HERE = {"target": {"kind": "grass", "map": [BUILDING[0], BUILDING[1]]}}
DOOR_OUT = {
    "target": {"kind": "warp", "map": [BUILDING[0], BUILDING[1]], "dest": [TOWN[0], TOWN[1]]},
}
RETURN_IN = {
    "target": {"kind": "warp", "map": [TOWN[0], TOWN[1]], "dest": [BUILDING[0], BUILDING[1]]},
}


def _resolved(objective, mapkey=None):
    return ResolvedObjective(
        objective=objective,
        target=(ResolvedTarget(group=mapkey[0], number=mapkey[1]) if mapkey else ResolvedTarget()),
        probes=(),
    )


def _train_objective(*, rationale="stand and grind", map=None):
    return Objective(
        objective_id="train_stand",
        revision=1,
        kind="train",
        target=Target(map=map),
        rationale=rationale,
    )


# -- RED: a door warp must REFUSE a nameless standing train objective -------------------------


@pytest.mark.parametrize(
    "facts,label",
    [
        (DOOR_OUT, "door OUT to the town"),
        (RETURN_IN, "return warp back IN to the building"),
    ],
)
def test_nameless_standing_train_refuses_door_warps(facts, label):
    """A nameless standing train grind is served only by the on-map run.  A door warp to
    another map is a different-map transit that does NOT train -- it must be ``False``, not
    left unjudged (``None``) so ranking can offer it as an equal advance move in/out."""
    goal = _train_objective()
    resolved = _resolved(goal)  # no map key -> goal_map is None (nameless standing)
    assert serves_goal(facts, resolved, graph=GRID) is False, label


def test_same_map_standing_train_still_serves_on_map_grass():
    """The committed on-map run remains the serving action for a standing nameless train
    objective (the authoritative broadening from PR#542 must not regress)."""
    assert serves_goal(GRASS_HERE, _resolved(_train_objective()), graph=GRID) is True


def test_same_map_named_train_refuses_door_out():
    """A same-map named train objective (goal_map == building here) also refuses the door OUT
    to the town: the walk/grass on the objective map serves, the door transit does not."""
    goal = _resolved(_train_objective(map="Building"), mapkey=BUILDING)
    assert serves_goal(DOOR_OUT, goal, graph=GRID) is False
    assert serves_goal(GRASS_HERE, goal, graph=GRID) is True


def test_foreign_map_train_door_out_toward_goal_still_serves():
    """Regression guard for the reach direction: a door that genuinely leads TOWARD a named
    foreign train target must still serve (reaching the training area is advance).  Player is
    in the building; the door (dest=town) moves provably closer to the named train goal on the
    town map."""
    goal = _resolved(_train_objective(map="Foreign"), mapkey=TOWN)  # goal (3,7)
    assert serves_goal(DOOR_OUT, goal, graph=GRID) is True
