"""Dex routing must not gate out species whose only wild method is fishing.

Regression (live, 2026-12-03, Route 19 / 12 / 13 Good Rod): Gyarados (#130, 15%)
and Seadra (#117, 4%) are fish-only dex entries on those routes, yet the objective
resolver reported ``GYARADOS (130) only via fishing on Route 19: not supported`` and
set ``blocked_route``. Fishing itself works (the Rod offer, the field.fish executor
and the bounded cast verifier are all covered in test_field_fishing.py); the blocker
is the navigation allowlist at navigation/objectives.py:11 excluding ``fishing`` as a
reachable wild method, so the engine would not route a dex objective toward a rare
fish at all. The fishing cast then "never bites for a rare fish" only because the
engine never drives the objective to the water the way it drives land/water methods.
"""

from types import SimpleNamespace

from pokegent.goals.models import AnyOfProbe, DexOwnedProbe, Objective
from pokegent.goals.validate import ResolvedObjective, ResolvedTarget
from pokegent.navigation import objectives as objectives_mod
from pokegent.navigation.models import NavigationNode, NavigationPlan, NavigationTarget
from pokegent.navigation.objectives import resolve_collect_navigation

# Route 19 map id (group, number) as encoded by the ROM wild headers. The exact value is
# irrelevant to the allowlist gate, but kept realistic for provenance.
_ROUTE19: tuple[int, int] = (3, 19)


def _gyarados_resolved() -> ResolvedObjective:
    objective = Objective(
        objective_id="dex_gyarados",
        revision=1,
        kind="dex",
        success_probes=(AnyOfProbe(children=(DexOwnedProbe(species=130),)),),
    )
    return ResolvedObjective(objective=objective, target=ResolvedTarget(species=130), probes=())


def _world() -> SimpleNamespace:
    return SimpleNamespace(
        # The only wild table containing Gyarados here is the Fishing method (Good Rod).
        wild_encounter_sources=lambda species: ((_ROUTE19, frozenset({"fishing"})),),
        tables=SimpleNamespace(species_name=lambda s: "GYARADOS"),
    )


def test_fish_only_species_is_routable_not_blocked(monkeypatch) -> None:
    """A dex target reachable ONLY by fishing must route, not become a blocked_route."""
    # Map-name rendering needs generated private data; it is only reached on the pre-fix
    # "not supported" path, so stub it to keep the test hermetic.
    monkeypatch.setattr(
        objectives_mod.map_names, "map_name", lambda *k, **kw: "Route 19"
    )
    resolved, _sources = resolve_collect_navigation(
        SimpleNamespace(map=None), _gyarados_resolved(), _world()
    )
    # Regression: before the fix resolve_collect_navigation returned an empty map set and
    # navigation_reason == "GYARADOS (130) only via fishing on Route 19: not supported",
    # which the builder surfaced as frame context["blocked_route"] and stalled dex hunting.
    assert _ROUTE19 in resolved.navigation_map_keys
    assert resolved.navigation_reason is None
    methods = dict(resolved.navigation_map_methods)
    assert "fishing" in methods.get(_ROUTE19, frozenset())


def test_fish_only_species_message_is_never_not_supported(monkeypatch) -> None:
    monkeypatch.setattr(
        objectives_mod.map_names, "map_name", lambda *k, **kw: "Route 19"
    )
    resolved, _ = resolve_collect_navigation(
        SimpleNamespace(map=None), _gyarados_resolved(), _world()
    )
    reason = resolved.navigation_reason or ""
    assert "not supported" not in reason
    assert "only via" not in reason


def _route19_plan() -> NavigationPlan:
    start = NavigationNode(map_group=3, map_number=19, x=0, y=0)
    target = NavigationTarget(map_group=3, map_number=19)
    return NavigationPlan(start=start, target=target, cost=1, route=(), unmet=())


def _wild_resolved(methods: frozenset[str]) -> ResolvedObjective:
    objective = Objective(objective_id="dex_gyarados", revision=1, kind="dex")
    return ResolvedObjective(
        objective=objective, target=ResolvedTarget(species=130), probes=(),
        navigation_map_keys=frozenset({(3, 19)}),
        navigation_map_methods=(((3, 19), methods),),
    )


def test_wild_route_step_flags_the_rod_cast_as_the_fishing_encounter() -> None:
    """Once routed to the fish map, the rod cast by fishable water is the encounter step."""
    from pokegent.navigation.adapter import NavigationAdapter
    from pokegent.options.models import Legality, Option

    # A legal rod cast ("field.fish", offered while facing fishable water).
    rod = Option(
        id="item:100:none",
        label="Use Good Rod",
        legality=Legality.LEGAL,
        executor_ref="field.fish",
        facts={"facing_tile": {"surfable": True}, "outcome": "casts the fishing rod"},
    )
    # A control grass/catch option that must NOT win when the only method is fishing.
    grass = Option(
        id="grass_tile",
        label="Walk into tall grass",
        legality=Legality.LEGAL,
        facts={"target": {"kind": "grass", "patch": "0:0"}, "steps": 1},
        executor_ref="field.walk",
    )
    resolved = _wild_resolved(frozenset({"fishing"}))
    plan = _route19_plan()
    picked = NavigationAdapter._wild_route_step([rod, grass], plan, resolved)
    assert picked is not None
    assert picked.id == rod.id
    assert picked.executor_ref == "field.fish"


def test_wild_route_step_does_not_use_rod_when_method_is_land_only() -> None:
    """Adding the fishing branch must not steal the grass encounter on a land-only route."""
    from pokegent.navigation.adapter import NavigationAdapter
    from pokegent.options.models import Legality, Option

    rod = Option(
        id="item:100:none",
        label="Use Good Rod",
        legality=Legality.LEGAL,
        executor_ref="field.fish",
        facts={"facing_tile": {"surfable": True}},
    )
    grass = Option(
        id="grass_tile",
        label="Walk into tall grass",
        legality=Legality.LEGAL,
        facts={"target": {"kind": "grass", "patch": "0:0"}, "steps": 1},
        executor_ref="field.walk",
    )
    resolved = _wild_resolved(frozenset({"land"}))
    plan = _route19_plan()
    picked = NavigationAdapter._wild_route_step([rod, grass], plan, resolved)
    assert picked is not None
    assert picked.id == grass.id  # land method: the grass encounter, never the rod

