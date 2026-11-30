"""Raw battle HP belongs only in operator events, never in the model's frame."""

import json
import struct
from types import SimpleNamespace as NS

import pytest

from pokegent.actions.battle import state as S
from pokegent.actions.battle.builder import BattleBuilder
from pokegent.events import EventType, MemoryEventLog
from pokegent.loop import Runner
from pokegent.options.models import DecisionFrame
from pokegent.options.registry import BuildContext
from pokegent.pipeline import Perception, PerceptionKind
from pokegent.state.scenes import SceneResult


def _battler(index, hp, max_hp, species):
    raw = bytearray(S.BM_SIZE)
    struct.pack_into("<H", raw, 0, species)
    raw[0x18:0x20] = bytes([6] * 8)
    struct.pack_into("<H", raw, 0x28, hp)
    raw[0x2A] = 50
    struct.pack_into("<H", raw, 0x2C, max_hp)
    return S.Battler(
        battler=index, side="opponent" if index & 1 else "player", present=True,
        status3=0, **S.decode_battle_mon(bytes(raw)),
    )


def _perception(flags=0, scene_id="battle.action", hp=137):
    block = S.BattleBlock(
        active=True, type_flags=flags, kind="wild", battlers_count=2,
        input_battlers=(0,), battlers=(_battler(0, 81, 123, 6), _battler(1, hp, 197, 145)),
    )
    snapshot = NS(
        battle=block, snapshot_seq=42, party=(), bag=(), player=NS(badges=()),
    )
    scene = SceneResult(scene_id=scene_id, confidence=1)
    draft = BattleBuilder().build(BuildContext(snapshot=snapshot, scene=scene))
    frame = DecisionFrame.from_options(
        draft.options, decision_id="synthetic-42", run_id="synthetic", snapshot_seq=42,
        scene_id=scene_id, scene_confidence=1, state_fingerprint=draft.state_fingerprint,
        context=draft.context,
    )
    return Perception(PerceptionKind.READY, snapshot, scene, frame)


def _emit(perception):
    events = MemoryEventLog("synthetic")
    runner = Runner(
        decider=NS(), executor=NS(perceiver=object()), perceiver=NS(), events=events,
    )
    runner._emit_options_built(perception)
    return events.of_type(EventType.OPTIONS_BUILT)[0].model_dump(mode="json")


@pytest.mark.parametrize("flags", [0, 0x1000], ids=["wild", "scripted-legendary"])
@pytest.mark.parametrize("scene_id", ["battle.action", "battle.moves_ui"])
def test_options_event_records_raw_hp_without_exposing_it_in_frame(flags, scene_id):
    perception = _perception(flags, scene_id)
    before = perception.frame.model_dump_json()
    event = _emit(perception)
    assert event["details"]["battle_raw"] == {
        "foe": {"battler": 1, "species": 145, "hp": 137, "max_hp": 197,
                "level": 50, "status1": 0},
        "player_active": {"battler": 0, "hp": 81, "max_hp": 123},
        "battle_type_flags": flags, "kind": "wild", "snapshot_seq": 42,
    }
    assert len(json.dumps(event["details"]["battle_raw"], separators=(",", ":"))) < 300
    assert event["public_visibility"] is False
    assert perception.frame.model_dump_json() == before
    # Player HP is observable; exact foe HP and maximum are hidden from context and all facts.
    assert "battle_raw" not in before
    assert "137" not in before and "197" not in before


def test_battle_raw_tracks_each_new_snapshot():
    first = _perception()
    second = _perception(hp=1)
    second.snapshot.snapshot_seq = 43
    second = Perception(
        second.kind, second.snapshot, second.scene,
        second.frame.model_copy(update={"snapshot_seq": 43}),
    )
    assert _emit(first)["details"]["battle_raw"]["foe"]["hp"] == 137
    raw = _emit(second)["details"]["battle_raw"]
    assert raw["foe"]["hp"] == 1 and raw["snapshot_seq"] == 43


@pytest.mark.parametrize("scene_id,missing_block", [("field.free", False), ("battle.action", True)])
def test_no_raw_payload_for_field_scene_or_missing_battle_block(scene_id, missing_block):
    perception = _perception()
    if missing_block:
        del perception.snapshot.battle
    perception = Perception(
        perception.kind, perception.snapshot, perception.scene,
        perception.frame.model_copy(update={"scene_id": scene_id}),
    )
    assert "battle_raw" not in _emit(perception)["details"]
