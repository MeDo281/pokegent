"""Private incident fixture. Edit EXPECTED and the engine fix, keep this loader.

Incident 20261205T010000.000000Z-SINGLE_TILE_NAV (One Island water, map 3:12, standing
``train`` objective): a Surf-capable player on open water is only offered SINGLE-TILE
surf/walk moves (tile:15:18, tile:14:16, each 1-2 steps) and oscillates 14:18/15:18/15:19
without a committed far target, so wild training never produces a real run (RUN_CHURN /
TILE_SPAM). The nav must instead surface a multi-step committed water-training run that
SERVES the objective so the agent stops micro-managing single tiles.
"""
import json
import os
from pathlib import Path

import pytest

EXPECTED = 'reach:'
FIXTURE = Path(__file__).parent / 'engine_single_tile_reach'


def run_frame():
    """Shared loader: returns (legal_pairs, snapshot, state) where legal_pairs is
    (option_id, facts) for every LEGAL option."""
    from pokegent.actions import FamilyConfig, Registries, register_all
    from pokegent.games.gen3.firered.maps.map_data import MapReader
    from pokegent.games.gen3.firered.maps.world import WorldAdapter
    from pokegent.games.gen3.firered.navigation import make_navigation_services
    from pokegent.games.gen3.firered.reader.memory_port import SnapshotMemoryReader
    from pokegent.games.gen3.firered.reader.reader import FireRedReader
    from pokegent.games.gen3.firered.rom.conformance import load_mgba_state_ram
    from pokegent.games.gen3.firered.rom.rom_data import identify_rom_file, require_supported
    from pokegent.goals.validate import validate
    from pokegent.options.models import Legality
    from pokegent.options.registry import BuildContext
    from pokegent.state.evidence import UiEvidenceReader

    rom_path = Path(os.environ["FIRERED_ROM_PATH"])
    profile = require_supported(identify_rom_file(rom_path))
    rom = rom_path.read_bytes()
    ram = load_mgba_state_ram(FIXTURE / "state.state")
    port = SnapshotMemoryReader({
        0x08000000: rom,
        0x03000000: ram.read_range(0x03000000, 0x8000),
        0x02000000: ram.read_range(0x02000000, 0x40000),
    })
    snapshot = FireRedReader(port, profile).read_snapshot()
    if not snapshot.usable:
        pytest.fail("Saved RAM is unusable: " + str(snapshot.health.read_errors))
    map_result = MapReader(port, profile).read()
    if not map_result.usable:
        pytest.fail("Saved map is unreadable: " + str(map_result.errors))
    snapshot = snapshot.with_ui(UiEvidenceReader(port, profile).read()).with_map(map_result.state)
    objective_data = json.loads((FIXTURE / "objective.json").read_text())
    navigation = make_navigation_services(
        rom, profile, events=None, needs_directory=bool(objective_data)
    )
    resolved = None
    if objective_data:
        verdict = validate(objective_data, directory=navigation.directory)
        if not verdict.ok:
            pytest.fail("Saved objective cannot be resolved: " + str(verdict.as_dicts()))
        resolved = verdict.resolved
    objective = resolved.objective if resolved else None
    event = json.loads((FIXTURE / "options.json").read_text())
    scene_id = event.get("scene_id")
    if scene_id not in ("field.free", "field.darkness", "field.trainer_vision", "menu.fly_map"):
        pytest.fail("This loader covers field options; capture a field options.built event first")
    world = WorldAdapter(rom, profile)
    registries = Registries.new()
    register_all(registries, FamilyConfig(
        objectives=lambda goal_id: resolved,
        graph=navigation.graph,
        navigation=navigation.navigation,
        options={"field": {"world": world, "tables": world.tables}},
    ))
    scene = registries.detectors.detect(snapshot)
    if scene.scene_id != scene_id or scene.busy:
        pytest.fail(
            f"Checkpoint scene {scene.scene_id} differs from event {scene_id}; recapture RAM"
        )
    frame = registries.builders.build(BuildContext(
        snapshot=snapshot, scene=scene,
        goal_id=objective.objective_id if objective else None,
        goal_revision=objective.revision if objective else None,
        objective=objective.rationale if objective else None,
        objective_kind=objective.kind if objective else None,
        forbid=tuple(objective.forbid) if objective else (),
    ), "incident")
    if frame is None:
        pytest.fail("No field builder registered for the saved scene")
    legal = [
        (option.id, dict(option.facts)) for option in frame.options
        if option.legality == Legality.LEGAL
    ]
    return legal, snapshot


def test_expected_legal_option():
    if not os.environ.get("FIRERED_ROM_PATH"):
        pytest.skip("FIRERED_ROM_PATH is unset; offline map options require the owner's ROM")

    legal, snapshot = run_frame()
    p = snapshot.map.player
    assert p is not None and p.surfing, (
        "Incident fixture must start a Surfing player on One Island water"
    )

    # RED condition: a committed water-training run must surface and serve the objective.
    reach_serving = [
        (oid, facts.get("serves_goal"), facts.get("surface"), facts.get("patch"))
        for oid, facts in legal
        if oid.startswith("reach:") and facts.get("target", {}).get("kind") == "grass"
    ]
    assert reach_serving, (
        f"No committed water-training reach surfaced; player=({p.x},{p.y}) surfing={p.surfing}. "
        f"Enum nav ids: {sorted(oid for oid, _f in legal if not oid.startswith(('teach', 'swap')))}"
    )
    serving = [row for row in reach_serving if row[1] is True]
    assert serving, (
        "Water-training reach exists but never serves the train objective: "
        f"{reach_serving}"
    )
