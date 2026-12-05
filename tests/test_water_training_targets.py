"""Harden PR#542 ``water_training_targets`` with parametrized edge-case regressions.

The fix surfaces a committed Surf-training ``reach:`` run (kind ``grass``, run pole = the
two farthest reachable water tiles) for a Surfing player on open water.  These tests pin
the edge cases that must NOT regress:

* a Surfing player with no second reachable water tile (a 1-tile pond) must emit NO reach
  from a same-tile pair and must not crash -- the single-hop path keeps serving;
* a non-Surfing player (or a player not currently on the water) must emit nothing;
* the run pole must be the two farthest reachable water tiles, deterministically.

All tests run on a synthetic 5x5 grid (no ROM required), which keeps them offline and fast.
"""
import pytest
from test_field_targets_hidden_flags import _state

from pokegent.actions.field.nav import Navigator
from pokegent.actions.field.surf.nav import is_swimmer
from pokegent.actions.field.targets import water_training_targets

WALL = 0x1401  # impassable (collision bit), not surfable
WATER = 0x1001  # metatile 1 -> MB_OCEAN_WATER (surfable) under the test grid attributes
ATTRIBUTES = ((0, 0), (1, 0x15))  # metatile 0 -> MB_NORMAL, metatile 1 -> water


def _build(water, player=(2, 2), surfing=True):
    """A 5x5 DemoMap walled everywhere except the given ``water`` surfable tiles."""
    state = _state(())
    blocks = [WALL] * (19 * 19)
    for y in range(5):
        for x in range(5):
            blocks[(y + 7) * 19 + x + 7] = WALL
    for x, y in water:
        blocks[(y + 7) * 19 + x + 7] = WATER
    return state.model_copy(update={
        "grid": state.grid.model_copy(update={"blocks": tuple(blocks), "attributes": ATTRIBUTES}),
        "player": state.player.model_copy(update={
            "surfing": surfing, "elevation": 1, "x": player[0], "y": player[1],
            "avatar_x": player[0], "avatar_y": player[1],
            "save_x": player[0], "save_y": player[1],
            "prev_x": player[0], "prev_y": player[1],
            "position_consistent": True,
        }),
    })


def _reachable(state, nav):
    """The water tiles the Surfing player can actually reach as a swimmer."""
    search = nav.search()
    out = set()
    for y in range(state.layout.height):
        for x in range(state.layout.width):
            if not state.tile(x, y).surfable:
                continue
            node = search.best_at(x, y)
            if node is not None and is_swimmer(nav, node):
                out.add((x, y))
    return out


# -- edge case (1): a Surfing player with no second reachable water tile ----------------------

@pytest.mark.parametrize("geometry,player", [
    ([(2, 2)], (2, 2)),                            # one lone water tile, all walls
    ([(1, 1)], (1, 1)),                            # off-centre lone water tile
])
def test_one_tile_pond_emits_no_water_reach(geometry, player):
    """A reach from a degenerate farthest-pair (pair == same tile) must never surface.

    ``water_training_targets`` returns the empty list so the ordinary single-hop / tile
    enumeration survives untouched; it must not crash or emit a self-pair reach.
    """
    state = _build(geometry, player=player)
    reach = _reachable(state, Navigator(state))
    assert len(reach) == 1, f"test precondition: exactly one reachable water tile, got {reach}"
    assert water_training_targets(state, Navigator(state)) == []  # no crash, no self-pair reach


def test_single_tile_pond_is_not_a_vacuous_test():
    """Sanity: the harness CAN emit a reach when a second water tile exists, so the
    one-tile assertions above are meaningful (not false-passing)."""
    state = _build([(2, 2), (2, 3)], player=(2, 2))
    targets = water_training_targets(state, Navigator(state))
    assert len(targets) == 1 and targets[0].option_id.startswith("reach:")


# -- edge case (2): a non-Surfing player must never fire water_training_targets ---------------

@pytest.mark.parametrize("water,player,surfing", [
    # standing on water but not currently Surfing (cannot run the loop)
    ([(2, 2), (2, 3), (3, 2), (3, 3)], (2, 2), False),
    # on land entirely away from water
    ([(2, 2), (2, 3), (3, 2), (3, 3)], (1, 0), False),
])
def test_non_surf_player_emits_no_water_target(water, player, surfing):
    state = _build(water, player=player, surfing=surfing)
    assert water_training_targets(state, Navigator(state)) == []


# -- edge case (3): the run pole must be the two farthest reachable water tiles ---------------

def test_run_pole_is_farthest_reachable_pair():
    """An L-shaped pond: the only maximal pair is (0,1)-(2,3) (span 4), and the reach
    option must pin that pair -- not an arbitrary adjacent pair or a same-row hop."""
    state = _build([(0, 1), (1, 1), (2, 1), (2, 2), (2, 3)], player=(1, 1))
    nav = Navigator(state)
    reachable = _reachable(state, nav)
    targets = water_training_targets(state, nav)
    assert len(targets) == 1
    first, last = targets[0].info["endpoints"]
    assert {first, last} == {(0, 1), (2, 3)}, (
        f"run pole must be the farthest pair, got {(first, last)}"
    )
    assert first in reachable and last in reachable and first != last
    # deterministic option id pinned to a pole, stable across builds
    assert targets[0].option_id == "reach:0:1"
    assert targets[0].info["surface"] == "water"


def test_run_pole_span_is_globally_maximal_across_reachable():
    """Generic: whichever pair wins, its Manhattan span equals the maximum over every
    reachable water tile (never an arbitrary shorter pair)."""
    state = _build([(x, 1) for x in range(5)] + [(2, 2)], player=(1, 1))
    nav = Navigator(state)
    reachable = _reachable(state, nav)
    assert len(reachable) >= 2
    targets = water_training_targets(state, nav)
    assert len(targets) == 1
    first, last = targets[0].info["endpoints"]
    span = abs(first[0] - last[0]) + abs(first[1] - last[1])
    widest = max(
        abs(a[0] - b[0]) + abs(a[1] - b[1]) for a in reachable for b in reachable
    )
    assert span == widest, f"run pole {(first, last)} span {span} != widest {widest}"
    # same build yields the same run pole (deterministic)
    again = water_training_targets(state, Navigator(state))
    assert again == targets
