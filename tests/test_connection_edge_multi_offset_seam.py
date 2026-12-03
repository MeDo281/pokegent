"""Graph seam selection for a map with several connections on the same border.

Six Island Water Path (group 3, num 60) declares three west connections at
different y-offsets: Green Path (offset 0, 3/59), Six Island (offset 40, 3/18)
and Ruin Valley (offset 80, 3/61) on its 24x100 west edge.  The executor-layer
seam pinning for these (#501) is in the frame builder; but the navigation graph's
``_connection_edge`` used ``next()`` over same-direction connections, which always
picked the *first* west connection (offset 0 -> Green Path) and never produced the
Ruin Valley edge.  Because Green Path is only 20 tall, a source plystone at
``x=0,y=80..99`` mapped its destination out of bounds and the graph returned no
edge at all -- so the objective planner reported ``no path known from
SixIsland_WaterPath to SixIsland_RuinValley``.

The planner must pick, for each source seam tile, the same-direction connection
whose computed destination tile is actually in that destination map, so that the
offset-80 seam tile (x=0,y=89, the walkable sliver at the bottom-left shore) yields
an edge into Ruin Valley.

Synthetic map data only; the connection rows mirror the real WaterPath header.
"""

from pokegent.games.gen3.firered.maps.map_constants import MAP_OFFSET
from pokegent.games.gen3.firered.maps.map_schema import (
    ConnectionInfo,
    MapGrid,
    MapIdentity,
    MapLayoutInfo,
    MapState,
)
from pokegent.navigation.capabilities import CapabilityState
from pokegent.navigation.graph import NavigationGraph

# Real Sevii WaterPath connection rows (pret data/maps/SixIsland_WaterPath/map.json).
GREEN_PATH = (3, 59)
SIX_ISLAND = (3, 18)
RUIN_VALLEY = (3, 61)

SOURCE_W, SOURCE_H = 24, 100
GREEN_W, GREEN_H = 72, 20   # real: 72x20
SIX_W, SIX_H = 24, 30       # real: 24x30
RV_W, RV_H = 48, 40         # real: 48x40


def _identity(g, n, name):
    return MapIdentity(
        group=g, number=n, name=name, layout_id=1, region_section_id=0,
        map_type=0, map_type_name="route", weather=0, cave=0, floor_num=0,
        battle_type=0, music=0, biking_allowed=True, allow_escaping=True,
        allow_running=True, identity_verified=True,
    )


def _layout(width, height):
    return MapLayoutInfo(
        width=width, height=height, border_width=6, border_height=6,
        border=(0,) * 36, primary_tileset=0, secondary_tileset=0, layout_ptr=0,
    )


def _map(g, n, name, width, height, connections=()):
    cols = width + 2 * MAP_OFFSET
    rows = height + 2 * MAP_OFFSET
    state = MapState(
        identity=_identity(g, n, name),
        layout=_layout(width, height),
        grid=MapGrid(
            columns=cols, rows=rows, blocks=(0,) * (cols * rows),
            attributes=((0, 0),),
        ),
        connections=connections,
    )
    return state


class _BInfo:
    kind = "normal"
    surfable = False


class _BProvider:
    @staticmethod
    def behavior_info(behavior):
        return _BInfo()


def _graph():
    green = _map(*GREEN_PATH, "SixIsland_GreenPath", GREEN_W, GREEN_H)
    six = _map(*SIX_ISLAND, "SixIsland", SIX_W, SIX_H)
    rv = _map(*RUIN_VALLEY, "SixIsland_RuinValley", RV_W, RV_H)
    source = _map(3, 60, "SixIsland_WaterPath", SOURCE_W, SOURCE_H,
                  connections=(
                      ConnectionInfo(direction="W", offset=0,
                                     dest_group=GREEN_PATH[0],
                                     dest_number=GREEN_PATH[1],
                                     dest_name="SixIsland_GreenPath",
                                     knowledge="observed"),
                      ConnectionInfo(direction="W", offset=40,
                                     dest_group=SIX_ISLAND[0],
                                     dest_number=SIX_ISLAND[1],
                                     dest_name="SixIsland", knowledge="observed"),
                      ConnectionInfo(direction="W", offset=80,
                                     dest_group=RUIN_VALLEY[0],
                                     dest_number=RUIN_VALLEY[1],
                                     dest_name="SixIsland_RuinValley",
                                     knowledge="observed"),
                  ))
    maps = {
        (3, 60): source,
        GREEN_PATH: green,
        SIX_ISLAND: six,
        RUIN_VALLEY: rv,
    }
    graph = NavigationGraph(maps, provider=_BProvider())
    return graph, source


def _caps():
    return CapabilityState()


def test_offset_80_seam_tile_crosses_into_ruin_valley():
    graph, source = _graph()
    # Bottom-left shore sliver at x=0,y=89 is walkable land and sits on the
    # Ruin Valley (offset 80) seam. It must yield a west edge into Ruin Valley.
    edge = graph._connection_edge(source, graph.node((3, 60), 0, 89), "W", _caps())
    assert edge is not None
    assert edge.kind == "connection"
    assert edge.destination.map_key == RUIN_VALLEY
    assert edge.destination.x == RV_W - 1  # east border of Ruin Valley
    assert edge.destination.y == 9         # 89 - 80


def test_offset_40_seam_tile_still_crosses_into_six_island():
    graph, source = _graph()
    edge = graph._connection_edge(source, graph.node((3, 60), 0, 45), "W", _caps())
    assert edge is not None and edge.destination.map_key == SIX_ISLAND
    assert edge.destination.y == 5  # 45 - 40


def test_offset_0_seam_tile_still_crosses_into_green_path():
    graph, source = _graph()
    edge = graph._connection_edge(source, graph.node((3, 60), 0, 5), "W", _caps())
    assert edge is not None and edge.destination.map_key == GREEN_PATH
    assert edge.destination.y == 5  # 5 - 0
