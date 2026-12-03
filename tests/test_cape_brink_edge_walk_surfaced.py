"""Cape Brink regression: a no-route objective must not suppress the local edge-walk exit.

``NavigationAdapter.annotate`` stamped every frame option ``no_route:True`` when the
objective's plan() returned cost-is-None with an empty route (e.g. a dex-count
objective with no reachable species ring). That wrongly hid the S edge toward Two
Island town -- a connection the player can physically walk to from the current map --
boxing the player in. A locally-reachable edge-walk/connection option must stay
surfaced; only genuinely-unreachable nav is suppressed.
"""

from pokegent.navigation.adapter import NavigationAdapter
from pokegent.navigation.models import NavigationNode, NavigationPlan, NavigationTarget
from pokegent.options.models import Legality, Option

START = NavigationNode(3, 12, 10, 20)  # Cape Brink
DEX_TARGET = NavigationTarget(3, 49)  # Four Island: no reachable species ring from here


class _FakeGraph:
    """Minimal graph: the annotate no-route branch only consults route_script_unknown."""

    def route_script_unknown(self, plan):  # noqa: ANN001
        return None


def _no_route_plan() -> NavigationPlan:
    # A dex-count objective with no reachable ring: no path, so cost is None and
    # route is empty -- exactly the plan() result that used to suppress the exit.
    return NavigationPlan(START, DEX_TARGET, cost=None, route=())


def _edge_exit_option() -> Option:
    return Option(
        id="edge:S:3:13",
        label="Leave the area to the south, toward Two Island town",
        legality=Legality.LEGAL,
        executor_ref="field.walk",
        facts={"target": {"kind": "edge", "direction": "S"}},
    )


def _idle_tile_option() -> Option:
    return Option(
        id="tile:10:20",
        label="Walk in place",
        legality=Legality.LEGAL,
        executor_ref="field.walk",
        facts={"target": {"kind": "tile", "x": 10, "y": 20}},
    )


def test_no_route_plan_keeps_local_edge_exit_surfaced():
    adapter = NavigationAdapter(_FakeGraph())  # type: ignore[arg-type]
    plan = _no_route_plan()
    options, annotated = adapter.annotate(
        [_edge_exit_option(), _idle_tile_option()], None, None, plan=plan
    )
    by_id = {o.id: o for o in options}
    assert annotated is plan

    edge = by_id["edge:S:3:13"]
    # The local edge-walk exit stays surfaced: it is NOT no_route-suppressed just
    # because the dex objective has no reachable route.
    assert "no_route" not in edge.facts
    assert edge.facts.get("blocked_route") is None

    # Genuinely-unreachable nav on the same plan is still suppressed as before.
    assert by_id["tile:10:20"].facts.get("no_route") is True
    assert by_id["tile:10:20"].facts.get("blocked_route") == "no path known"

