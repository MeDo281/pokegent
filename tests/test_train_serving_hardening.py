"""Harden PR#542's serving.py train broadening with parametrized edge-case regressions.

The fix lets a committed training run (tall grass, cave floor, or open-water surf, all
``kind == 'grass'``) mark ``serves_goal`` for a train objective that is same-map or names
no map (goal_map is None).  These tests pin the guard rails:

* a train objective on a DIFFERENT map must still refuse the foreign-map run
  (serves == False) -- the broadening must not over-serve across maps;
* a standing 'train' objective with NO level/map target (e.g. only a member/species probe)
  must still surface the grass reach as serving (serves == True);
* multi-clause goal_text (e.g. "train Kadabra to level 55 ... then challenge Elite Four")
  must not crash the serves decision.

The existing authoritative rule -- same-map or nameless = serves, different-map = refuse --
is asserted, never re-broadened.
"""
import pytest

from pokegent.goals.models import Objective, Target
from pokegent.goals.validate import ResolvedObjective, ResolvedTarget
from pokegent.navigation.serving import serves_goal

# facts for a committed open-water surf run (kind grass) on DemoMap (3, 5)
GRASS_WATER = {"target": {"kind": "grass", "map": [3, 5]}}
HERE = (3, 5)


def _resolved(objective, target: ResolvedTarget):
    return ResolvedObjective(objective=objective, target=target, probes=())


def _train_objective(*, rationale="stand and grind", species=None, map=None):
    return Objective(
        objective_id="train_harden",
        revision=1,
        kind="train",
        target=Target(species=species, map=map),
        rationale=rationale,
    )


# -- edge case (4): a DIFFERENT-map train goal must not serve a foreign grass run ------------

@pytest.mark.parametrize("rationale,map", [
    ("stand and grind", "SeafoamIslands_B4F"),      # a plain foreign-map train goal
    ("train Kadabra to level 55 ... then challenge Elite Four", "VictoryRoad"),  # multi-clause
])
def test_different_map_train_goal_refuses_grass_reach(rationale, map):
    """There are reachable surf/grass runs HERE, but the train objective names another map:
    a run on this map is NOT the act of training for it, so it must serve == False."""
    objective = _train_objective(rationale=rationale, map=map)
    resolved = _resolved(objective, ResolvedTarget(group=9, number=9))  # goal map (9,9)
    assert serves_goal(GRASS_WATER, resolved) is False


def test_different_map_train_goal_refuses_reach_even_without_map_attr_on_facts():
    # the reach facts carry their map; a nameless goal_map (from resolution) on a foreign
    # target tile is the same refusal
    objective = _train_objective(map="Route21")
    resolved = _resolved(objective, ResolvedTarget(group=9, number=9))
    assert serves_goal(GRASS_WATER, resolved) is False


# -- edge case (5): a standing train goal (no level / no map) must serve the run ------------

@pytest.mark.parametrize("species,probe_rationale", [
    (None, "stand and grind"),                                   # bare standing train goal
    (63, "train Kadabra to level 55 ... then challenge Elite Four"),  # species, multi-clause
])
def test_standing_train_goal_without_level_still_serves_grass_reach(species, probe_rationale):
    """A standing train objective with no map AND no level/party probe is still a grind the
    committed run fulfils; the broadening (goal_map is None) must surface it as serving."""
    objective = _train_objective(rationale=probe_rationale, species=species)
    resolved = _resolved(objective, ResolvedTarget())  # no map key -> goal_map is None
    assert serves_goal(GRASS_WATER, resolved) is True


def test_multi_clause_goal_text_does_not_crash_serves_decision():
    """'... then challenge Elite Four' must not break parsing for the serves decision on
    either leg of the branching rule."""
    standing = _train_objective(rationale="train Kadabra to level 55 ... then challenge Elite Four")
    assert serves_goal(GRASS_WATER, _resolved(standing, ResolvedTarget())) is True
    foreign = _train_objective(rationale="train Kadabra to level 55 ... then challenge Elite Four",
                               map="CeruleanCave")
    assert serves_goal(GRASS_WATER, _resolved(foreign, ResolvedTarget(group=1, number=74))) is False


# -- positive regression: the incident's same-map water run still serves ----------------------

def test_same_map_train_goal_serves_water_grass_reach():
    objective = _train_objective(rationale="train Abra to level 55", map="DemoMap")
    resolved = _resolved(objective, ResolvedTarget(group=3, number=5))  # same map as HERE
    assert serves_goal(GRASS_WATER, resolved) is True
