"""Icefall Cave 1F thin ice: break a tile twice and drop to B1F.

pret ``src/field_tasks.c`` gives FOUR_ISLAND_ICEFALL_CAVE_1F (map group 1, number
111) the ``STEP_CB_ICE`` callback.  Stepping onto thin ice (MB_THIN_ICE) cracks that
tile; stepping onto the cracked tile (MB_CRACKED_ICE) breaks it and plays
``warphole`` to FOUR_ISLAND_ICEFALL_CAVE_B1F (1,112), putting the player on the same
map-local x,y.  The ROM has no warp row on those tiles, so this is a map-specific
field option: walk to a safe neighbour, cross the thin tile, step back and cross the
now cracked tile to fall.  Crossing thin ice once remains ordinary walking.
"""

from __future__ import annotations

from pokegent.actions.field import nav as N
from pokegent.actions.field import targets as T
from pokegent.games.gen3.firered.maps.map_behaviors import behavior_info
from pokegent.games.gen3.firered.maps.map_schema import MapState
from pokegent.games.gen3.firered.reader.schemas import StateSnapshot
from pokegent.options.models import Legality, Option

#: executor/postcondition refs (names an option may carry)
BREAK_ICE = "field.break_ice"
PC_FALL_DONE = "field.thin_ice_fall_done"

#: pret ``include/constants/map_groups.h``: the two Icefall Cave floors involved
ICEFALL_CAVE_1F = (1, 111)
ICEFALL_CAVE_B1F = (1, 112)

#: the tile kinds this option may act on, in live RAM
ICE_KINDS = ("thin_ice", "cracked_ice")


def target(
    option_id: str,
    at: tuple[int, int],
    source: tuple[int, int],
    direction: N.Facing,
) -> T.Target:
    """Walk to ``source``, face the ice at ``at``, then crack/break it.

    ``final="break_ice"`` tells the field macro to cross the thin tile, step back and
    cross it again (a cracked tile is one step) instead of pressing A.
    """
    x, y = at
    return T.Target(
        option_id,
        "fall",
        "break_ice",
        f"Break the ice at ({x},{y}) and drop to B1F",
        (T.Approach(source, direction),),
        at=at,
        press=direction,
        info={
            "at": [x, y],
            "source": [source[0], source[1]],
            "direction": direction,
            "dest": list(ICEFALL_CAVE_B1F),
        },
    )


def _ice_tiles(state: MapState) -> list[tuple[int, int]]:
    return [
        (x, y)
        for y in range(state.layout.height)
        for x in range(state.layout.width)
        if behavior_info(state.behavior(x, y)).kind in ICE_KINDS
    ]


def _approach(state: MapState, at: tuple[int, int]) -> list[tuple[tuple[int, int], N.Facing]]:
    """Safe standing tiles next to ``at`` and the direction from them to the ice."""
    cracked = behavior_info(state.behavior(*at)).kind == "cracked_ice"
    out: list[tuple[tuple[int, int], N.Facing]] = []
    for direction in N.DIRECTIONS:
        dx, dy = N.VECTOR[direction]
        sx, sy = at[0] - dx, at[1] - dy
        if not state.in_grid(sx, sy) or state.collision(sx, sy):
            continue
        source = behavior_info(state.behavior(sx, sy)).kind
        # A cracked tile is never floor.  A thin retreat tile cannot be cracked twice
        # safely (stepping back onto it would break it), so the composite fall needs a
        # solid neighbour.  A single step onto an already cracked tile is still fine
        # from thin ice: the player leaves it.
        if source == "cracked_ice":
            continue
        if source == "thin_ice" and not cracked:
            continue
        out.append(((sx, sy), direction))
    return out


def _unsafe_prefix(state: MapState, plan: T.Plan, at: tuple[int, int]) -> bool:
    """Whether the walking prefix would fall before the chosen break tile.

    Crossing thin ice once is ordinary walking (it cracks the tile).  Crossing a live
    cracked tile, entering the same thin tile twice, or crossing the break tile itself
    would drop the player early, so such an approach is refused.
    """
    entered: set[tuple[int, int]] = set()
    for move in plan.moves:
        dst = move.dst
        if dst == at:
            return True
        kind = behavior_info(state.behavior(*dst)).kind
        if kind == "cracked_ice":
            return True
        if kind == "thin_ice":
            if dst in entered:
                return True
            entered.add(dst)
    return False


def offer(
    snapshot: StateSnapshot,
    state: MapState,
    nav: N.Navigator,
    search: N.Search,
) -> list[Option]:
    """One fall option per reachable thin/cracked tile on Icefall Cave 1F.

    Fail closed: no option on another map, for a tile that is not live thin/cracked
    ice, or when no safe neighbour is reachable right now (the navigation plan is the
    reachability proof).
    """
    if (state.identity.group, state.identity.number) != ICEFALL_CAVE_1F:
        return []
    options: list[Option] = []
    for at in _ice_tiles(state):
        option_id = f"fall:{ICEFALL_CAVE_1F[0]}:{ICEFALL_CAVE_1F[1]}:{at[0]}:{at[1]}"
        best: tuple[int, T.Plan, tuple[int, int], N.Facing] | None = None
        for source, direction in _approach(state, at):
            candidate = target(option_id, at, source, direction)
            plan = T.plan_target(nav, search, candidate)
            if plan is None or _unsafe_prefix(state, plan, at):
                continue
            if best is None or (plan.cost, plan.length) < (best[0], best[1].length):
                best = (plan.cost, plan, source, direction)
        if best is None:
            continue
        _, plan, source, direction = best
        cracked = behavior_info(state.behavior(*at)).kind == "cracked_ice"
        options.append(
            Option(
                id=option_id,
                label=f"Break the ice at ({at[0]},{at[1]}) and drop to B1F",
                description=(
                    f"Walk to ({source[0]},{source[1]}), cross the thin ice at "
                    f"({at[0]},{at[1]}), step back and cross it again to break it. "
                    "The player falls to Four Island Icefall Cave B1F on the same tile."
                    if not cracked
                    else (
                        f"Walk to ({source[0]},{source[1]}) and step onto the cracked "
                        f"ice at ({at[0]},{at[1]}). The player falls to Four Island "
                        "Icefall Cave B1F on the same tile."
                    )
                ),
                legality=Legality.LEGAL,
                facts={
                    "target": {
                        "kind": "fall",
                        "map": list(ICEFALL_CAVE_1F),
                        "at": [at[0], at[1]],
                        "dest": list(ICEFALL_CAVE_B1F),
                        "source": [source[0], source[1]],
                        "direction": direction,
                    },
                    "destination": "Four Island Icefall Cave B1F",
                    "tile": "cracked_ice" if cracked else "thin_ice",
                    "steps": plan.length,
                    "grass_tiles": plan.grass_tiles,
                    "encounter_tiles": plan.encounter_tiles,
                    "ledges": plan.ledges,
                    "one_way": plan.ledges > 0,
                    "script_tiles": plan.script_tiles,
                    "forced_tiles": plan.forced_tiles,
                },
                executor_ref=BREAK_ICE,
                executor_args={
                    "x": at[0],
                    "y": at[1],
                    "source_x": source[0],
                    "source_y": source[1],
                    "direction": direction,
                    "dest_group": ICEFALL_CAVE_B1F[0],
                    "dest_number": ICEFALL_CAVE_B1F[1],
                },
                postcondition_ref=PC_FALL_DONE,
                verb="BREAK_ICE",
                expected_postcondition=("the player stands on the lower floor at the same tile"),
            )
        )
    return options


def fall_done(ctx) -> bool:
    """Postcondition: the readable map is B1F and the player is on the same x,y."""
    after = getattr(ctx.after, "map", None)
    if after is None or after.player is None:
        return False
    if (after.identity.group, after.identity.number) != ICEFALL_CAVE_B1F:
        return False
    return (after.player.avatar_x, after.player.avatar_y) == (
        int(ctx.args["x"]),
        int(ctx.args["y"]),
    )


__all__ = [
    "BREAK_ICE",
    "ICEFALL_CAVE_1F",
    "ICEFALL_CAVE_B1F",
    "ICE_KINDS",
    "PC_FALL_DONE",
    "fall_done",
    "offer",
    "target",
]
