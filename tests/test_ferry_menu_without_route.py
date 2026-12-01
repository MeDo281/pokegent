"""Seven Island ferry menu (variant 255) must be labelled even when the plan has no ferry step.

Live 2026-12-01 (Mattermost ops-7ab68ef7ef74): the harbor sailor's destination menu is the
dynamic multichoice 255 (DrawSeagallopDestinationMenu). It was only decoded when the navigation
plan contained a matching ferry edge, so with no usable plan every row stayed ``choice:N``
UNKNOWN, only the B escape was offered and the player could never choose Five Island.

Only invented map data.
"""

from types import SimpleNamespace

from pokegent.navigation.adapter import NavigationAdapter

# value -> (group, number, warp, x, y): Vermilion 0, One 1, Two 2, Three 3, Four 4, Five 5,
# Six 6, Seven 7
NAMES = [
    "Vermilion_City",
    "One_Island",
    "Two_Island",
    "Three_Island",
    "Four_Island",
    "Five_Island",
    "Six_Island",
    "Seven_Island_Harbor",
]
WARPS = [(v, (30 + v, v, 0, 1, 1)) for v in range(8)]


def _fake(plan=None):
    states = {
        (30 + v, v): SimpleNamespace(identity=SimpleNamespace(name=NAMES[v])) for v in range(8)
    }
    graph = SimpleNamespace(_seagallop_warps=WARPS, state=lambda key: states.get(tuple(key)))
    return SimpleNamespace(plan=lambda *_a: plan, graph=graph)


def _snapshot(value=7):
    group, number = WARPS[value][1][:2]
    return SimpleNamespace(
        player=SimpleNamespace(map_group=group, map_num=number),
        ui=SimpleNamespace(script=SimpleNamespace(script_ptr=0x1234)),
    )


def test_page_one_rows_are_labelled_without_a_ferry_plan():
    rows = NavigationAdapter.ferry_menu_entries(_fake(), _snapshot(), None, 6, None, menu_id=0xFF)

    assert rows == (
        ("ferry:0", "Vermilion City"),
        ("ferry:1", "One Island"),
        ("ferry:2", "Two Island"),
        ("ferry:3", "Three Island"),
        ("ferry:more", "Other destinations"),
        ("ferry:exit", "Exit"),
    )


def test_page_two_offers_five_island_without_a_ferry_plan():
    rows = NavigationAdapter.ferry_menu_entries(_fake(), _snapshot(), None, 5, None, menu_id=0xFF)

    assert rows == (
        ("ferry:4", "Four Island"),
        ("ferry:5", "Five Island"),
        ("ferry:6", "Six Island"),
        ("ferry:more", "Other destinations"),
        ("ferry:exit", "Exit"),
    )


def test_other_menus_and_known_rows_are_left_alone():
    known = (("pc:bill", "Bill's PC"),) * 5
    assert (
        NavigationAdapter.ferry_menu_entries(_fake(), _snapshot(), None, 5, known, menu_id=0xFF)
        == known
    )
    assert (
        NavigationAdapter.ferry_menu_entries(_fake(), _snapshot(), None, 6, None, menu_id=7) is None
    )
    off_harbor = SimpleNamespace(player=SimpleNamespace(map_group=1, map_num=1), ui=None)
    assert (
        NavigationAdapter.ferry_menu_entries(_fake(), off_harbor, None, 5, None, menu_id=0xFF)
        is None
    )
