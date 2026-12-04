"""RED-first: an already-consumed collect source must be closed, never surfaced as a claim.

Live Mt Ember Ruby Path B5F (item 373, incident 20261204T194152): the incident save already ran
the pickup -- FLAG_HIDE_RUBY(138) and FLAG_GOT_RUBY(733) are BOTH set, the gem object is despawned,
and item 373 is absent from the bag.  The pickup script ``setflag FLAG_GOT_RUBY`` (733) without any
preceding ``checkflag``, so the npc-kind taken-flag detector in ``_collect_sources_for`` returned
``None`` and ``collect_sources`` classified the consumed source ``status='locked'`` (hide flag set).
The engine then kept offering ``claim:1`` (and certifying ``talk:1``) against a nonexistent object,
so the decider pressed A on empty air forever.

The fix teaches the detector to fall back to the first ``setflag`` (mirroring the item_ball branch),
so ``collect_sources`` sees taken_flag=733, the consumed condition (hide 138 + taken 733 both set)
yields ``status='used'`` and the source is dropped -- no ``claim``/``talk`` is offered.
"""
import os

import pytest
from test_probe_primitives import snapshot

from pokegent.actions.field.builder import FieldBuilder
from pokegent.games.gen3.firered.maps.world import CollectSource, WorldAdapter
from pokegent.games.gen3.firered.reader.schemas import FlagSet
from pokegent.goals.models import Objective
from pokegent.goals.validate import ResolvedObjective, ResolvedTarget
from pokegent.options.registry import BuildContext
from pokegent.state.scenes import SceneResult

B5F = (1, 102)
RUBY = 373
LOCAL_ID = 1
HIDE_RUBY = 138
GOT_RUBY = 733
ROM_XY = (7, 7)
TILE = (7, 3)


def _real_world() -> WorldAdapter:
    """World built from the caller's FIRERED_ROM_PATH (skipped when no ROM is available)."""
    path = os.environ.get("FIRERED_ROM_PATH")
    if not path:
        pytest.skip("FIRERED_ROM_PATH unset; ROM-backed collect-source test skipped")
    return WorldAdapter.from_rom_file(path)


def _consumed_snapshot():
    """A FireRed snapshot whose flags carry FLAG_HIDE_RUBY + FLAG_GOT_RUBY (pickup already ran)."""
    return snapshot().model_copy(
        update={"flags": FlagSet(set_ids=(HIDE_RUBY, GOT_RUBY))}
    )


def test_collect_sources_closes_a_consumed_source():
    """RED: a source whose hide+taken flags are both SET must NOT be reported as claimable.

    Fails on the unpatched engine: the B5F Ruby source is classified ``status='locked'``
    (hide flag set, npc kind) because the detector missed taken_flag 733, so the engine offered
    ``claim:1``.  With the fix the consumed source is ``'used'`` and dropped from the returned set.
    """
    world = _real_world()
    sources = world.collect_sources(_consumed_snapshot(), RUBY)
    locked = [s for s in sources if s.status == "locked"]
    assert locked == [], (
        "a consumed collect source (hide+taken set) must not surface as claimable/locked: %s"
        % [(s.object_id, s.status) for s in sources]
    )


def test_builder_never_claims_a_source_already_marked_used():
    """Invariant guard: even if a 'used' source reaches the builder it must never emit a claim.

    ``collect_sources`` marks a consumed source ``'used'``; the claim path only ever acts on
    ``status=='locked'`` sources, so a ``'used'`` source can never yield a ``claim:`` option.
    """
    from types import SimpleNamespace

    def objectives(_goal):
        return ResolvedObjective(
            Objective(objective_id="collect_ruby", revision=1, kind="collect"),
            ResolvedTarget(group=B5F[0], number=B5F[1], x=TILE[0], y=TILE[1], item=RUBY),
            (),
        )

    consumed = CollectSource(
        B5F, "Mt Ember, Ruby Path B5F", LOCAL_ID, "npc", ROM_XY[0], ROM_XY[1],
        RUBY, HIDE_RUBY, "used", spawned_by=None, taken_flag_id=GOT_RUBY,
    )
    world = SimpleNamespace(
        collect_sources=lambda _snap, _item: (consumed,), view=lambda _snap: None,
    )
    builder = FieldBuilder(field_menu=False, objectives=objectives, world=world)
    from test_ruby_sealed_pedestal_claim import _state_at
    state = _state_at(TILE)
    snap = snapshot().model_copy(update={"map": state})
    ctx = BuildContext(
        snapshot=snap,
        scene=SceneResult(scene_id="field.free", confidence=1, detector="synthetic"),
        goal_id="collect_ruby",
    )
    draft = builder.build(ctx)
    assert not any(o.id.startswith("claim:") for o in draft.options)
