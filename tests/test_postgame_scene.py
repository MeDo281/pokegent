"""Synthetic live-0365 Quest Log load callback regression; no game data."""

from types import SimpleNamespace

import pytest

from pokegent.actions.field.detect import build_detectors as field_detectors
from pokegent.actions.menu.dialog.detect import build_detectors as dialog_detectors
from pokegent.actions.menu.system_flow.detect import build_detectors
from pokegent.games.gen3.firered.reader.schemas import (
    FlagSet,
    Health,
    Player,
    ReadError,
    StateSnapshot,
    VarTable,
)
from pokegent.games.gen3.firered.reader.ui import UiEvidenceReader, _Sec
from pokegent.games.gen3.firered.reader.ui_schemas import (
    FieldEvidence,
    MainEvidence,
    MenuEvidence,
    ScriptEvidence,
    TaskEvidence,
    TextEvidence,
    UiEvidence,
)
from pokegent.games.gen3.firered.rom.rom_data import load_profiles
from pokegent.options.registry import BuilderRegistry
from pokegent.pipeline import Perceiver, PerceptionKind
from pokegent.state.scenes import DetectorRegistry


def snapshot(ptr, *, profile=None):
    profile = profile or load_profiles().get("firered-us-rev0")
    # Exercise the reader's actual profile lookup, including Thumb normalization.
    callback = UiEvidenceReader(None, profile)._fn(_Sec("main"), ptr)
    return StateSnapshot.create(
        rom_profile=profile.profile_id,
        snapshot_seq=1,
        health=Health(valid=True),
        flags=FlagSet(),
        vars=VarTable(),
        player=Player(
            name="Test", gender="male", tid=0, sid=0, map_group=1, map_num=76,
            map_layout_id=1, x=6, y=6, money=0, coins=0,
        ),
        ui=UiEvidence(
            valid=True,
            callback_id=callback.label,
            main=MainEvidence(valid=True, confidence=1, callback2=callback),
            tasks=TaskEvidence(valid=True, confidence=1, active=()),
            text=TextEvidence(valid=True, confidence=1),
            script=ScriptEvidence(valid=True, confidence=1),
            menu=MenuEvidence(valid=True, confidence=1),
            field=FieldEvidence(valid=True, confidence=1),
            confidence={"main": 1, "tasks": 1},
        ),
    )


@pytest.mark.parametrize("ptr", [0x080572D8, 0x080572D9])
def test_quest_log_map_load_waits_without_claiming_controllable_field(ptr):
    state = snapshot(ptr)
    result = DetectorRegistry(build_detectors()).detect_all(state).result
    assert result.scene_id == "title.main", result.evidence
    assert result.busy
    assert result.evidence["phase"] == "quest_log_map_load"
    assert state.ui.main.callback2.name == "CB2_LoadMapForQLPlayback"
    assert state.ui.main.callback2.verified
    perception = Perceiver(
        SimpleNamespace(read_snapshot=lambda: state),
        DetectorRegistry((*build_detectors(), *field_detectors(), *dialog_detectors())),
        BuilderRegistry(),
    ).perceive("postgame-load")
    assert perception.kind is PerceptionKind.BUSY
    assert perception.frame is None  # No input option can be offered during the load.


@pytest.mark.parametrize("ptr", [0x080568E0, 0x080568E1])
def test_live_0373_return_to_field_music_callback_is_map_transition(ptr):
    state = snapshot(ptr)
    registry = DetectorRegistry((*build_detectors(), *field_detectors(), *dialog_detectors()))
    result = registry.detect_all(state).result
    assert state.ui.main.callback2.name == "CB2_ReturnToFieldContinueScriptPlayMapMusic"
    assert result.scene_id == "field.map_transition", result.evidence


@pytest.mark.parametrize("ptr", [0x080572D6, 0x080572DA, 0x081FFFF1])
def test_other_unknown_callbacks_still_fail_closed(ptr):
    result = DetectorRegistry(build_detectors()).detect_all(snapshot(ptr)).result
    assert result.scene_id == "scene.unknown"
    assert result.evidence["reason"] == "no_detector_matched"


def test_missing_profile_symbol_does_not_guess_from_raw_callback():
    profile = load_profiles().get("firered-us-rev0")
    profile = profile.model_copy(update={"symbols": {
        name: entry for name, entry in profile.symbols.items()
        if name != "CB2_LoadMapForQLPlayback"
    }})
    state = snapshot(0x080572D9, profile=profile)
    result = DetectorRegistry(build_detectors()).detect_all(state).result
    assert result.scene_id == "scene.unknown"


def test_load_callback_does_not_bypass_invalid_core_gate():
    state = snapshot(0x080572D9).model_copy(update={"health": Health(
        valid=False, read_errors=(ReadError(
            subsystem="save_blocks", code="invalid", message="synthetic invalid core",
        ),),
    )})
    result = DetectorRegistry(build_detectors()).detect_all(state).result
    assert result.is_invalid
