"""ROM-script static encounters use the existing field object interaction path."""

from types import SimpleNamespace

import pytest
from test_field_targets_hidden_flags import _object, _state
from test_no_objective_local_movement import _context

from pokegent.actions.field.builder import FieldBuilder
from pokegent.games.gen3.firered.maps.world import DexFacts, WorldAdapter, WorldView
from pokegent.goals.models import Objective
from pokegent.goals.validate import ResolvedObjective, ResolvedTarget


class SyntheticWorld(WorldAdapter):
    def __init__(self, script):
        self.rom = bytes(0x100) + script
        self._wild = {}
        self.tables = SimpleNamespace(species_name=lambda species: str(species))

    def view(self, snapshot):
        return WorldView((), (), (), DexFacts(0, 0, ()), ())


def _frame(*, species=145, hidden=False, map_key=(1, 95), script=None,
           kind="dex", distance=0, role="npc"):
    obj = _object(7, role=role, x=2, y=3 + distance, script_ptr=0x08000100,
                  hidden_flag_id=49, hidden_flag_set=hidden)
    state = _state((obj,))
    state = state.model_copy(update={"identity": state.identity.model_copy(update={
        "group": 1, "number": 95, "name": "Synthetic Plant",
    })})
    goal = Objective(objective_id="static", revision=1, kind=kind)
    resolved = ResolvedObjective(goal, ResolvedTarget(
        group=map_key[0], number=map_key[1], species=species,
    ), ())
    # setwildbattle 145, 50, item=0; dowildbattle; end.
    world = SyntheticWorld(script if script is not None else b"\xb6\x91\x00\x32\x00\x00\xb7\x02")
    return FieldBuilder(world=world, objectives=lambda _: resolved, field_menu=False).build(
        _context(state, goal_id="static")
    )


@pytest.mark.parametrize("kind", ["dex", "collect"])
@pytest.mark.parametrize("distance", [0, 1])
def test_static_species_offers_goal_serving_object_interaction(kind, distance):
    draft = _frame(kind=kind, distance=distance)
    option = next((o for o in draft.options if o.id == "talk:7" and o.chooseable), None)
    assert option is not None, [o.id for o in draft.options]
    assert option.facts["serves_goal"] is True
    assert option.facts["steps"] == distance
    assert option.executor_ref == "field.talk_to"
    assert option.executor_args["local_id"] == 7


def test_static_species_follows_script_call():
    script = b"\x04\x06\x01\x00\x08\x02\xb6\x91\x00\x32\x00\x00\xb7\x03"
    assert any(o.id == "talk:7" and o.facts.get("serves_goal") is True
               for o in _frame(script=script).options)


@pytest.mark.parametrize("kwargs", [
    {"species": 25},
    {"hidden": True},
    {"hidden": None},
    {"map_key": (1, 87)},
    {"script": b"\xb6\x91\x00\x32\x00\x00\x02"},
    {"script": b"\xff"},
    {"script": b"\x05\x00\x01\x00\x08"},
])
def test_unmatched_hidden_other_map_or_unproven_battle_does_not_offer_object(kwargs):
    assert all(o.id != "talk:7" for o in _frame(**kwargs).options)


def test_legendary_special_battle_start_is_a_static_encounter():
    # setwildbattle 145, 50, item 0; special 312 (StartLegendaryBattle); end.
    script = b"\xb6\x91\x00\x32\x00\x00\x25\x38\x01\x02"
    assert any(o.id == "talk:7" and o.facts.get("serves_goal") is True
               for o in _frame(script=script).options)


def test_unrelated_special_is_not_a_battle_start():
    script = b"\xb6\x91\x00\x32\x00\x00\x25\x57\x01\x02"
    assert all(o.id != "talk:7" for o in _frame(script=script).options)


def test_item_ball_sprite_encounter_also_serves_the_goal():
    # Electrode-style encounters use the item-ball sprite and an item:<id> option.
    options = _frame(role="item_ball").options
    assert any(o.id == "item:7" and o.facts.get("serves_goal") is True for o in options), [
        (o.id, o.facts.get("serves_goal")) for o in options]
