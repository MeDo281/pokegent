""""Mt Ember Ruby B5F surfacing" blocker (2026-12-03, live-confirmed).

A collect objective for a key-item that the build classifies as a floor ``npc``
pickup (not an ``item_ball``) must still surface an interact/approach: the
resolved navigation target has to carry the pickup coordinates so the sealed
floor's ``_objective_tiles`` emits a reachable approach tile.  Before the fix,
``resolve_collect_navigation`` propagated ``x,y`` only for ``item_ball``
sources, so a ``npc``-kind key-item pickup resolved with ``x=None``/``y=None``
and the sealed floor offered no pick-up option at all.
"""

from types import SimpleNamespace

from pokegent.games.gen3.firered.maps.world import CollectSource
from pokegent.goals.models import Objective
from pokegent.goals.validate import ResolvedObjective, ResolvedTarget
from pokegent.navigation.objectives import resolve_collect_navigation

RUBY = 206  # Celio's Ruby key item


def _source(kind="npc", x=28, y=10) -> CollectSource:
    return CollectSource((1, 137), "Mt Ember Ruby Path B5F", 7, kind, x, y,
                         RUBY, 0x30, "available")


def _resolve(kind, target, **world):
    objective = Objective(objective_id="collect_mtember_rubypath_b5f",
                          revision=1, kind=kind)
    resolved = ResolvedObjective(objective=objective, target=target, probes=())
    out = resolve_collect_navigation(SimpleNamespace(), resolved,
                                     SimpleNamespace(**world))[0]
    return out.navigation_target


def test_npc_kind_key_item_pickup_carries_approach_coordinates() -> None:
    # A floor pick-up the fixture classified as an NPC gift (live B5F Ruby) must
    # still surface an interact tile: the resolved target keeps its x/y so the
    # builder emits a tile/interact option on the sealed floor.
    source = _source()
    target = _resolve("collect", ResolvedTarget(item=RUBY),
                      collect_sources=lambda snapshot, item: (source,))
    assert target is not None
    assert (target.map_key, target.npc, target.item) == (
        (1, 137), 7, RUBY)
    assert (target.x, target.y) == (source.x, source.y)


def test_item_ball_key_item_pickup_carries_approach_coordinates() -> None:
    source = _source(kind="item_ball", x=29, y=11)
    target = _resolve("collect", ResolvedTarget(item=RUBY),
                      collect_sources=lambda snapshot, item: (source,))
    assert target is not None
    assert (target.x, target.y) == (source.x, source.y)
