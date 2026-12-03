"""A dismount landing group may span the west map border (a connection ring tile at
x=-1) and still abut in-bounds shore tiles. The canon/option target must never be an
out-of-bounds tile, or the executor rejects it with E_BAD_ARGS ('argument x below 0').
"""
from test_field_targets_hidden_flags import _state
from test_probe_primitives import snapshot

from pokegent.actions.field.builder import FieldBuilder
from pokegent.actions.field.nav import Navigator
from pokegent.actions.field.surf.targets import landing_groups
from pokegent.games.gen3.firered.maps.map_schema import ConnectionInfo
from pokegent.options.registry import BuildContext
from pokegent.state.scenes import SceneResult


def border_shore_state():
    """Shore at the north edge whose landings reach the west border tile (x=-1).

    Land row y=0 spans map x=-1..3; water fills everything below (y>=1) and extends
    into the x=-1 connection ring, so the swimmer can step north onto (-1,0), (0,0),
    (1,0) ... from the water. The whole row is one connected land piece, so it is a
    single landing group whose sorted members[-] pick (-1,0) first.
    """
    state = _state(())
    blocks = [0x1001] * (19 * 19)  # water everywhere
    for x in range(-1, 4):          # land row y=0
        blocks[7 * 19 + x + 7] = 0x3000
    return state.model_copy(update={
        'grid': state.grid.model_copy(update={'blocks': tuple(blocks),
            'attributes': ((0, 0), (1, 0x15))}),
        'player': state.player.model_copy(update={'surfing': True, 'elevation': 1,
            'avatar_x': 1, 'x': 1, 'avatar_y': 2, 'y': 2}),
        'connections': (ConnectionInfo(direction='W', offset=0, dest_group=3,
            dest_number=16, dest_name='AnotherRoute'),),
    })


def frame(state):
    return FieldBuilder(field_menu=False).build(BuildContext(
        snapshot=snapshot().model_copy(update={'map': state}),
        scene=SceneResult(scene_id='field.free', confidence=1, detector='synthetic'),
        goal_id=None,
    ))


def test_dismount_group_spanning_border_picks_in_bounds_canon():
    state = border_shore_state()
    nav = Navigator(state)
    search = nav.search()
    groups = landing_groups(state, nav, search)
    # Sanity: the west-border land is reachable so a border landing exists.
    assert any(g.canon[0] < 0 for g in groups) or any(
        t[0] < 0 for g in groups for t in g.landings), (
        'probe never found an out-of-bounds landing; geometry is wrong')
    # The canon must be inside the map rectangle even when a border tile is present.
    for g in groups:
        assert 0 <= g.canon[0] < state.layout.width, (
            f'out-of-bounds dismount canon x={g.canon[0]}: {g.option_id}')


def test_dismount_option_never_references_out_of_bounds_coordinates():
    state = border_shore_state()
    options = [o for o in frame(state).options if o.chooseable]
    dismounts = [o for o in options if o.executor_ref == 'field.dismount']
    assert dismounts, 'expected at least one dismount option from the border shore'
    for o in dismounts:
        x = o.executor_args.get('x')
        y = o.executor_args.get('y')
        assert x is not None and 0 <= x < state.layout.width, (
            f'dismount {o.id} targets x={x} (out of bounds)')
        assert y is not None and 0 <= y < state.layout.height, (
            f'dismount {o.id} targets y={y} (out of bounds)')
