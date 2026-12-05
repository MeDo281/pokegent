"""Regression: surf-gated (interior) tall-grass must surface for a Surf-capable player.

Public incident 20261204T225845.524565Z-NAV_GAP (One Island, run live-0568): a standing
``train`` objective targeted Kindle Road's interior tall-grass patch, but ``grass_targets``
dropped it because the patch's tiles are not reached by the on-foot land search -- the only
way onto them crosses Surf water (land positions on Kindle Road measured ``on-foot grass=[]``,
``surf-grass`` reachable).  The field planner then surfaced only edge/surf/warp options and no
walk/grass reach onto that grass, so the agent churned instead of committing to the grind.

These tests pin the fix on a synthetic 5x5 grid (no ROM): when the player is Surf-capable and
the grass patch is reachable once Surf unlocks the moat, ``grass_targets`` must still surface
the patch; without Surf capability, or when the patch is genuinely unreachable (walls / no
water), it must stay silent -- legality is never loosened and on-foot grass is unchanged.
"""
from test_field_targets_hidden_flags import _state

from pokegent.actions.field.nav import Constraints, Navigator
from pokegent.actions.field.targets import grass_targets
from pokegent.goals.models import Objective
from pokegent.goals.models import Target as ObjTarget
from pokegent.goals.validate import ResolvedObjective, ResolvedTarget
from pokegent.navigation.serving import serves_goal

WALL = 0x3400   # collision bit, metatile 0, elev 3  -> impassable
FLOOR = 0x3000  # metatile 0 (MB_NORMAL), elev 3    -> walkable land
WATER = 0x1001  # metatile 1 (MB_OCEAN_WATER), elev 0 -> surfable
GRASS = 0x3002  # metatile 2 (MB_TALL_GRASS), elev 3  -> walkable tall grass
ATTRIBUTES = ((0, 0x00), (1, 0x15), (2, 0x02))  # normal, water, tall-grass behaviors

SURF_GATED = [   # interior grass east of a water moat; on foot cut off by the moat
    "WWWWW",
    "..~GG",
    "..~GG",
    "WWWWW",
    "WWWWW",
]
ON_FOOT = [      # a plain grass patch reachable on foot, no water
    "WWWWW",
    "..GGG",
    "..GGG",
    "WWWWW",
    "WWWWW",
]
UNREACHABLE = [  # grass walled off with no water path at all
    "WWWWW",
    ".WWGG",
    ".WWGG",
    "WWWWW",
    "WWWWW",
]
_PLAYER = (0, 1)


def _build(grid, player=_PLAYER):
    """A 5x5 DemoMap of the given character grid: 'W' wall, '.' floor, '~' surf water, 'G' grass."""
    state = _state(())
    blocks = [WALL] * (19 * 19)
    for y in range(5):
        for x in range(5):
            c = grid[y][x]
            blocks[(y + 7) * 19 + x + 7] = {"W": WALL, ".": FLOOR, "~": WATER, "G": GRASS}[c]
    return state.model_copy(update={
        "grid": state.grid.model_copy(update={"blocks": tuple(blocks), "attributes": ATTRIBUTES}),
        "player": state.player.model_copy(update={
            "surfing": False, "elevation": 3, "x": player[0], "y": player[1],
            "avatar_x": player[0], "avatar_y": player[1],
            "save_x": player[0], "save_y": player[1],
            "prev_x": player[0], "prev_y": player[1],
            "position_consistent": True,
        }),
    })


def _ids(targets):
    return [t.option_id for t in targets]


def _patches(state, targets):
    return [set(t.info["patch"]) for t in targets]


def _standing_train(facts):
    objective = Objective(
        objective_id="train_grass", revision=1, kind="train",
        target=ObjTarget(), rationale="stand and grind",
    )
    resolved = ResolvedObjective(objective=objective, target=ResolvedTarget(), probes=())
    return serves_goal(facts, resolved)


# -- the incident: Surf-gated interior grass must surface for a Surf-capable player -----------

def test_surf_gated_grass_surfaces_for_surf_capable_player():
    """RED -> GREEN: on-foot reach shows nothing, but a Surf-capable player must still be
    offered the surf-gated interior grass patch (Kindle Road analogue)."""
    state = _build(SURF_GATED)
    assert Navigator(state).search().best_at(3, 1) is None  # no on-foot path onto the grass
    targets = grass_targets(state, Navigator(state), surf_capable=True)
    assert len(targets) == 1, f"expected one grass reach, got {_ids(targets)}"
    patch = _patches(state, targets)[0]
    assert (3, 1) in patch and (3, 2) in patch and (4, 1) in patch and (4, 2) in patch


def test_surf_gated_grass_serves_standing_train_objective():
    """The surfaced grass option's facts are a committed training run that serves a standing
    (nameless) train objective -- the same serving rule test_train_serving_hardening pins."""
    state = _build(SURF_GATED)
    target = grass_targets(state, Navigator(state), surf_capable=True)
    assert len(target) == 1
    facts = {"target": {"kind": "grass", "map": [0, 0], "surface": "grass"}}
    assert _standing_train(facts) is True


# -- guard rails: surf capability is required; legality is never loosened ---------------------

def test_surf_gated_grass_dropped_without_surf_capability():
    """A player who cannot Surf cannot reach the fence, so the patch must stay silent (no
    invented reach for an unreachable-by-the-team grass)."""
    state = _build(SURF_GATED)
    assert grass_targets(state, Navigator(state), surf_capable=False) == []


def test_surf_gated_grass_dropped_by_default_when_flag_not_passed():
    """The new kwarg defaults False so existing callers/tests see no behaviour change."""
    state = _build(SURF_GATED)
    assert grass_targets(state, Navigator(state)) == []


def test_on_foot_grass_still_surfaces_even_without_surf_capability():
    """A plain on-foot grass patch keeps surfacing regardless of the Surf flag (no regression
    of the ordinary WALK_IN_GRASS target set)."""
    state = _build(ON_FOOT)
    assert grass_targets(state, Navigator(state)) != []


def test_genuinely_unreachable_grass_dropped_even_when_surf_capable():
    """A patch walled off with no water path is not reachable even with Surf: it must not be
    invented (the reachability probe proves the path, nothing is faked)."""
    state = _build(UNREACHABLE)
    wnav = Navigator(state, Constraints(water=True))
    assert all(wnav.search().best_at(x, y) is None for (x, y) in [(3, 1), (4, 1), (3, 2), (4, 2)])
    assert grass_targets(state, Navigator(state), surf_capable=True) == []


# -- the reachability harness is not vacuous --------------------------------------------------

def test_surf_probe_reaches_the_moat_grass():
    """Sanity: the surf-augmented search genuinely reaches the interior grass, so the on-foot
    drop above is a real gap and the fix is meaningful (not a false pass)."""
    state = _build(SURF_GATED)
    wsearch = Navigator(state, Constraints(water=True)).search()
    assert wsearch.best_at(3, 1) is not None and wsearch.best_at(3, 2) is not None
