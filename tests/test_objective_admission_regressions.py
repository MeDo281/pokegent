"""Regression tests for issue #556: objective-admission regressions from #553/#554.

#553/#554 added "objective already-satisfied" admission protection to
``pokegent/goals/store.py`` (``ObjectiveStore._already_satisfied``) and
``pokegent/goals/validate.py``. An independent review found two regressions:

(A) A valid compound reach objective -- ``target {"map": MAP}`` with
    ``success_probes [{"kind": "map_arrival", "map": MAP}, {"kind": "flag", "flag": 1}]``
    where the flag is NOT set -- is falsely rejected as ``objective_already_satisfied``
    because admission only checks the satisfied subset (map_arrival true, flag
    excluded) even though the objective as a whole is not complete.

(B) Explicit ``dex_owned`` / ``dex_count`` success_probes (constructor
    ``derived=False``, so not auto-added from the target) bypass the
    already-satisfied protection entirely: they are accepted even when the tracker
    would complete them immediately.

Maintainer review additions (same gap, wider surface):

(C) ``collect`` objectives with ``target.species``: the derived ``dex_owned`` probe
    is covered by the protection, but an EXPLICIT ``dex_owned`` probe for an
    already-owned species bypasses it exactly like (B).

(D) Mixed true/false dex conjunctions: one satisfied probe (explicit
    ``dex_owned`` for an already-owned species) AND one unsatisfied probe
    (explicit ``dex_count`` above the owned count). The satisfied subset must never
    prove whole-objective completion: the compound must not be fully-rejected,
    must not self-complete, and must require the remaining probe.

These tests assert the DESIRED behaviour. Against the current (unfixed) source the
RED tests fail; the companion/GREEN tests document behaviour that is already correct
and must not change. The different-map/tile, unknown-snapshot and unsupported
custom-probe controls in ``test_objective_already_satisfied.py`` are retained.
Test-only: no production code is modified.
"""

import importlib

import pytest

# Shared synthetic helpers from the already-satisfied admission test module.
from test_objective_already_satisfied import (
    MAP,
    assert_rejected_cleanly,
    snapshot,
    store_with_active,
)

from pokegent.goals.tracker import MILESTONE_COMPLETED, ObjectiveTracker


@pytest.fixture(autouse=True)
def map_resolution(monkeypatch):
    """Same map-name resolution the shared fixture uses: every name resolves to the
    synthetic MAP key except ``Nowhere`` (which stays unknown)."""
    module = importlib.import_module("pokegent.goals.validate")
    monkeypatch.setattr(module, "resolve_map", lambda name: None if name == "Nowhere" else (3, 7))
    monkeypatch.setattr(module.map_names, "map_name", lambda group, number: "MAP_PEWTER_CITY")


def compound_reach(revision, *, objective_id=None, probes=None):
    """A reach objective on the current map with explicit success probes."""
    return {
        "objective_id": objective_id or f"compound{revision}",
        "revision": revision,
        "kind": "reach",
        "target": {"map": MAP},
        "success_probes": probes
        or [
            {"kind": "map_arrival", "map": MAP},
            {"kind": "flag", "flag": 1},
        ],
    }


def explicit_dex(revision, *, probes, objective_id=None):
    """A dex objective whose success is given by an EXPLICIT probe (not derived)."""
    target = {}
    for probe in probes:
        if probe["kind"] == "dex_owned":
            target["species"] = probe["species"]
        elif probe["kind"] == "dex_count":
            target["count"] = probe["min"]
    return {
        "objective_id": objective_id or f"explicitdex{revision}",
        "revision": revision,
        "kind": "dex",
        "target": target,
        "success_probes": probes,
    }


def collect_species(revision, *, species, probes=None, objective_id=None):
    """A ``collect`` objective with ``target.species``: collecting a Pokemon.

    ``probes=None`` leaves success to the derived ``dex_owned`` probe; otherwise the
    success is given by EXPLICIT probes (constructor ``derived=False``).
    """
    return {
        "objective_id": objective_id or f"collect{revision}",
        "revision": revision,
        "kind": "collect",
        "target": {"species": species},
        **({"success_probes": probes} if probes is not None else {}),
    }


# ---------------------------------------------------------------------------
# (A) compound reach: same-map map_arrival + flag probe
# ---------------------------------------------------------------------------


def test_compound_reach_same_map_unset_flag_is_accepted_not_rejected(tmp_path):
    """RED (#556 A): standing on the map with the flag still unset means the
    objective is NOT complete, so admission must accept it -- the satisfied
    map_arrival subset alone must not prove the whole objective is done."""
    store = store_with_active(tmp_path)
    store.bind_snapshot(lambda: snapshot())  # on MAP, flag 1 NOT set

    result = store.propose(compound_reach(2))

    assert result.accepted is True
    assert store.current().objective_id == "compound2"
    assert store.current().revision == 2


def test_compound_reach_same_map_all_true_is_rejected(tmp_path):
    """Companion (GREEN): when every probe is satisfied (on the map AND flag set)
    the objective genuinely is already complete and must be rejected cleanly."""
    store = store_with_active(tmp_path)
    store.bind_snapshot(lambda: snapshot(flags=(1,)))  # on MAP, flag 1 set

    result = store.propose(compound_reach(2))

    assert_rejected_cleanly(store, result)


def test_compound_reach_unreadable_snapshot_does_not_prove_completion(tmp_path):
    """Companion (GREEN): unknown/unreadable facts must not prove completion. An
    unusable snapshot cannot establish the flag, so admission stays open."""
    store = store_with_active(tmp_path)
    store.bind_snapshot(lambda: snapshot(usable=False))

    result = store.propose(compound_reach(2))

    assert result.accepted is True
    assert store.current().revision == 2


def test_compound_reach_no_snapshot_bound_stays_accepted(tmp_path):
    """Companion (GREEN): with no snapshot bound at all, admission has no fresh RAM
    to prove completion and must not reject."""
    store = store_with_active(tmp_path)
    store.bind_snapshot(None)

    result = store.propose(compound_reach(2))

    assert result.accepted is True
    assert store.current().revision == 2


# ---------------------------------------------------------------------------
# (B) explicit dex_owned / dex_count probes bypass the protection
# ---------------------------------------------------------------------------


def test_explicit_dex_owned_unowned_species_is_accepted(tmp_path):
    """Companion (GREEN): an explicit dex_owned probe for a species the dex does NOT
    hold is a real, unmet objective and must be accepted (protection correctly off)."""
    store = store_with_active(tmp_path)
    store.bind_snapshot(lambda: snapshot(owned=(1, 2, 3)))  # 63 not owned

    result = store.propose(explicit_dex(2, probes=[{"kind": "dex_owned", "species": 63}]))

    assert result.accepted is True
    assert store.current().objective_id == "explicitdex2"
    assert store.current().revision == 2


def test_explicit_dex_owned_already_owned_species_is_typed_rejected(tmp_path):
    """RED (#556 B): an explicit dex_owned probe for a species already in the owned
    dex would be completed by the tracker immediately, so admission must reject it
    with the typed ``objective_already_satisfied`` reason instead of accepting it.
    The shared helper checks the persisted active file, history and revision floor,
    not just the in-memory revision."""
    store = store_with_active(tmp_path)
    store.bind_snapshot(lambda: snapshot(owned=(1, 2, 3, 63)))  # 63 already owned

    result = store.propose(explicit_dex(2, probes=[{"kind": "dex_owned", "species": 63}]))

    assert_rejected_cleanly(store, result)


def test_explicit_dex_count_already_met_is_typed_rejected(tmp_path):
    """RED (#556 B): an explicit dex_count probe whose minimum the dex already meets
    would be completed immediately, so admission must reject it typed, not accept.
    The shared helper checks the persisted active file, history and revision floor,
    not just the in-memory revision."""
    store = store_with_active(tmp_path)
    store.bind_snapshot(lambda: snapshot(owned=(1, 2, 3, 4, 5)))  # owned_count 5 >= 3

    result = store.propose(explicit_dex(2, probes=[{"kind": "dex_count", "min": 3}]))

    assert_rejected_cleanly(store, result)


def test_explicit_dex_count_not_met_is_accepted(tmp_path):
    """Companion (GREEN): an explicit dex_count probe below the current owned count
    is unmet and must be accepted (protection correctly off)."""
    store = store_with_active(tmp_path)
    store.bind_snapshot(lambda: snapshot(owned=(1, 2)))  # owned_count 2 < 3

    result = store.propose(explicit_dex(2, probes=[{"kind": "dex_count", "min": 3}]))

    assert result.accepted is True
    assert store.current().revision == 2


# ---------------------------------------------------------------------------
# (C) collect-species: derived probe covered, explicit probe bypasses
# ---------------------------------------------------------------------------


def test_collect_species_derived_owned_species_is_rejected(tmp_path):
    """Companion (GREEN): a ``collect`` objective whose ``target.species`` is already
    owned is represented by the derived ``dex_owned`` probe and must be rejected
    cleanly -- the protection already covers the derived path."""
    store = store_with_active(tmp_path)
    store.bind_snapshot(lambda: snapshot(owned=(1, 2, 3, 63)))  # 63 already owned

    result = store.propose(collect_species(2, species=63))

    assert_rejected_cleanly(store, result)


def test_collect_species_derived_unowned_species_is_accepted(tmp_path):
    """Companion (GREEN): a ``collect`` objective for a species the dex does NOT hold
    is unmet and must be accepted."""
    store = store_with_active(tmp_path)
    store.bind_snapshot(lambda: snapshot(owned=(1, 2, 3)))  # 63 not owned

    result = store.propose(collect_species(2, species=63))

    assert result.accepted is True
    assert store.current().objective_id == "collect2"
    assert store.current().revision == 2


def test_collect_species_explicit_owned_species_is_typed_rejected(tmp_path):
    """RED (#556 C): a ``collect`` objective with ``target.species`` whose success is
    given by an EXPLICIT ``dex_owned`` probe (constructor ``derived=False``) for a
    species already owned bypasses the protection exactly like the dex case: it is
    accepted even though the tracker would complete it immediately. Admission must
    reject it with the typed ``objective_already_satisfied`` reason. The shared helper
    checks the persisted active file, history and revision floor."""
    store = store_with_active(tmp_path)
    store.bind_snapshot(lambda: snapshot(owned=(1, 2, 3, 63)))  # 63 already owned

    result = store.propose(
        collect_species(2, species=63, probes=[{"kind": "dex_owned", "species": 63}])
    )

    assert_rejected_cleanly(store, result)


def test_collect_species_explicit_unowned_species_is_accepted(tmp_path):
    """Companion (GREEN): a ``collect`` objective with an EXPLICIT ``dex_owned`` probe
    for a species the dex does NOT hold is a real, unmet objective and must be
    accepted (protection correctly off)."""
    store = store_with_active(tmp_path)
    store.bind_snapshot(lambda: snapshot(owned=(1, 2, 3)))  # 63 not owned

    result = store.propose(
        collect_species(2, species=63, probes=[{"kind": "dex_owned", "species": 63}])
    )

    assert result.accepted is True
    assert store.current().objective_id == "collect2"
    assert store.current().revision == 2


# ---------------------------------------------------------------------------
# (D) mixed true/false dex conjunctions: a satisfied subset must never prove
#     whole-objective completion
# ---------------------------------------------------------------------------


def test_mixed_dex_conjunction_is_accepted_not_rejected_and_does_not_self_complete(tmp_path):
    """RED-guard (#556 D): a dex objective whose success is the CONJUNCTION of one
    SATISFIED probe (explicit ``dex_owned`` for a species already owned) AND one
    UNSATISFIED probe (explicit ``dex_count`` above the owned count). The compound is
    not complete, so admission must NOT fully-reject it on the satisfied subset -- it
    must accept the objective and require the remaining probe. And the accepted
    compound must not self-complete: no ``milestone_completed`` while the count is
    unmet, completion only once the remaining probe is met. A subset must never prove
    whole-objective completion. (Both probes are explicit: explicit probes replace the
    derived one, so this is the only way to express a mixed dex conjunction.)"""
    store = store_with_active(tmp_path)
    store.bind_snapshot(lambda: snapshot(owned=(63,)))  # 63 owned, count 1 < 5

    result = store.propose(
        {
            "objective_id": "mixeddex2",
            "revision": 2,
            "kind": "dex",
            "target": {"species": 63},
            "success_probes": [
                {"kind": "dex_owned", "species": 63},  # satisfied
                {"kind": "dex_count", "min": 5},  # unsatisfied
            ],
        }
    )

    assert result.accepted is True
    assert store.current().objective_id == "mixeddex2"
    assert store.current().revision == 2

    tracker = ObjectiveTracker(store=store)
    first = tracker.update(snapshot(owned=(63,)))  # owned true, count false
    assert MILESTONE_COMPLETED not in {event.type for event in first}
    assert tracker.completed is False

    remaining = tracker.update(snapshot(owned=(1, 2, 3, 4, 63)))  # both true
    assert MILESTONE_COMPLETED in {event.type for event in remaining}
    assert tracker.completed is True
