"""Bicycle facts and the deliberately narrow mount/dismount policy."""

from __future__ import annotations

from collections.abc import Iterable

from pokegent.games.gen3.firered.maps.map_schema import MapState
from pokegent.games.gen3.firered.reader.schemas import StateSnapshot
from pokegent.goals.validate import ResolvedObjective
from pokegent.options.models import Legality, Option

BICYCLE_ITEM_ID = 360
BIKE_VOUCHER_FLAG = 0x241
BICYCLE_FLAG = 0x271

#: Executors that walk, warp, surf or otherwise relocate the avatar.  Menu, item, party and
#: teach actions are deliberately absent: they never move a blocked player, so a dismount holds
#: the only way out while they remain chooseable.
MOVEMENT_EXECUTORS = frozenset(
    {
        "field.dismount",
        "field.enter_warp",
        "field.interact_with",
        "field.pick_up",
        "field.push_boulders",
        "field.start_surf",
        "field.talk_to",
        "field.travel_edge",
        "field.use_cut_door",
        "field.use_dig_teleport",
        "field.use_fly",
        "field.use_pc",
        "field.use_waterfall",
        "field.walk_in_grass",
        "field.walk_to",
        "special.press_switch",
    }
)


def moves_player(option: Option) -> bool:
    """Whether choosing ``option`` can move the avatar to another tile or map."""
    return option.chooseable and option.executor_ref in MOVEMENT_EXECUTORS


#: Off-map relocations that change map but are not a walk/warp/surf on the current map.
#: A mounted player with only these chooses (Fly/Dig up, objective on the current map)
#: cannot move toward it on foot, so the dismount fallback must not be suppressed by them.
_OFF_MAP_ONLY_EXECUTORS = frozenset({"field.use_fly", "field.use_dig_teleport"})


def _has_ground_move(option: Option) -> bool:
    """Whether ``option`` is a ground movement offer (excludes Fly/Dig off-map relocations)."""
    return moves_player(option) and option.executor_ref not in _OFF_MAP_ONLY_EXECUTORS


def has_bicycle(snapshot: StateSnapshot) -> bool:
    return snapshot.usable and any(
        item.item_id == BICYCLE_ITEM_ID and item.quantity > 0
        for pocket in snapshot.bag
        for item in pocket.items
    )


def mounted(state: MapState) -> bool:
    return bool(state.player and state.player.biking)


def option_allowed(
    snapshot: StateSnapshot, state: MapState, *, mounting: bool, serves: bool
) -> bool:
    if not has_bicycle(snapshot) or state.player is None:
        return False
    if mounting:
        return (serves and state.identity.biking_allowed
                and not state.player.biking and not state.player.surfing)
    return state.player.biking and (not state.identity.biking_allowed or not serves)


def dismount_option(snapshot: StateSnapshot, *, serves_goal: bool) -> Option:
    """The one verified dismount offer, built once for both bike paths."""
    registered = snapshot.registered_item
    action = (
        "Press SELECT to dismount the registered Bicycle."
        if registered == BICYCLE_ITEM_ID
        else "Use Bicycle from Key Items to walk on foot for this map or objective."
    )
    return Option(
        id="bike_off",
        label="Dismount the Bicycle",
        description=action,
        legality=Legality.LEGAL,
        facts={
            "mode": "biking",
            "serves_goal": serves_goal,
            "item_id": BICYCLE_ITEM_ID,
            "registered_item": registered,
            "uses_select": registered == BICYCLE_ITEM_ID,
        },
        executor_ref="field.toggle_bike",
        postcondition_ref="field.bike_off",
        verb="DISMOUNT_BICYCLE",
    )


def ensure_dismount_fallback(
    options: Iterable[Option], snapshot: StateSnapshot, state: MapState
) -> list[Option]:
    """Keep a legal dismount when a mounted player has no other way to move.

    ``options`` is the composed frame before it splits into the chooseable set and diagnostics.
    When no walk/warp/surf offer survives (an objective that just completed, a blocked shore
    strip), the mounted player must still be able to get off the Bicycle instead of freezing.
    """
    composed = list(options)
    if not mounted(state):
        return composed
    if not has_bicycle(snapshot) and snapshot.registered_item != BICYCLE_ITEM_ID:
        return composed
    if any(_has_ground_move(option) for option in composed if option.id != "bike_off"):
        return composed
    current = next((option for option in composed if option.id == "bike_off"), None)
    if current is not None and current.chooseable:
        return composed
    fallback = dismount_option(snapshot, serves_goal=False)
    return [option for option in composed if option.id != "bike_off"] + [fallback]


def options(
    snapshot: StateSnapshot, state: MapState, resolved: ResolvedObjective | None
) -> list[Option]:
    """Bicycle transport edges; execution remains the verified field toggle macro."""
    if not has_bicycle(snapshot) or state.player is None:
        return []
    here = (state.identity.group, state.identity.number)
    goal = resolved.target.map_key if resolved is not None else None
    if state.player.biking:
        # Keep a verified dismount fallback available while an objective still points at
        # another map.  The mounted route may leave us on an intermediate map (for example
        # Route 23 while the next objective is Route 24), and the caller may need to switch
        # back to the walking graph before taking that transition.  A frame with no other
        # movement offer is covered separately by ``ensure_dismount_fallback``.
        needed = (
            not state.identity.biking_allowed
            or bool(state.identity.cave)
            or (resolved is not None and goal != here)
        )
        if not needed:
            return []
        return [dismount_option(snapshot, serves_goal=needed)]
    if goal is None or goal == here:
        return []
    if not state.identity.biking_allowed or state.player.surfing:
        reason = "surfing" if state.player.surfing else "cycling forbidden on this map"
        return [Option(
            id="bike_on", label="Ride the Bicycle", description=f"Cannot ride: {reason}.",
            legality=Legality.UNAVAILABLE, facts={"reason": f"no_effect: {reason}"},
        )]
    registered = snapshot.registered_item
    if registered == BICYCLE_ITEM_ID:
        action = "Press SELECT to ride the registered Bicycle."
    elif registered == 0:
        action = "Register the Bicycle through Key Items once, then press SELECT to ride it."
    else:
        action = "The registered item is in use; use Bicycle from Key Items as a safe fallback."
    return [
        Option(
            id="bike_on",
            label="Ride the Bicycle",
            description=action,
            legality=Legality.LEGAL,
            facts={
                "mode": "on_foot",
                "serves_goal": True,
                "item_id": BICYCLE_ITEM_ID,
                "registered_item": registered,
                "uses_select": registered == BICYCLE_ITEM_ID,
            },
            executor_ref="field.toggle_bike",
            postcondition_ref="field.bike_on",
            verb="RIDE_BICYCLE",
        )
    ]
