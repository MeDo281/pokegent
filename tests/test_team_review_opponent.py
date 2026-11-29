"""Synthetic progression and ROM-table boundaries for preparation facts."""
import json
import os
from dataclasses import replace
from types import SimpleNamespace as N

import pytest
from test_team_review_fact import _ctx, _frame, _tables

from pokegent.actions import team_review as review_module
from pokegent.actions.field.builder import FieldBuilder
from pokegent.games.gen3.firered.reader.schemas import FlagSet
from pokegent.games.gen3.firered.rom.trainer import TrainerMon, TrainerParty
from pokegent.options.models import to_system_one_payload


class Trainers:
    def __init__(self, count=1):
        self.count = count

    def party(self, trainer_id):
        return TrainerParty(trainer_id, "Synthetic", (55,) * self.count,
                            (TrainerMon(1, 55),) * self.count)


def snapshot(badges=tuple(range(1, 9)), flags=()):
    return N(player=N(badges=badges), flags=FlagSet(set_ids=flags))


def test_center_delivers_next_opponent_unknown_without_rom(monkeypatch):
    monkeypatch.delenv("FIRERED_ROM_PATH", raising=False)
    payload = to_system_one_payload(_frame(FieldBuilder(tables=_tables()).build(_ctx())))
    assert "unknown" in payload["state"]["team_review"]["next_opponent"]


@pytest.mark.parametrize("flags,name,trainer_id", [
    ((), "Lorelei", 410), ((1208,), "Bruno", 411),
    ((1208, 1209), "Agatha", 412), ((1208, 1209, 1210), "Lance", 413),
])
def test_first_unbeaten_elite_four(flags, name, trainer_id):
    assert review_module.next_opponent(snapshot(flags=flags), Trainers(), _tables()) == {
        "name": name, "trainer_id": trainer_id, "source": "flags",
        "confidence": "verified", "party": [["Species1", 55, "Normal"]],
    }


@pytest.mark.parametrize("badges,name,trainer_id", [
    ((), "Brock", 414), ((1,), "Misty", 415), ((1, 2), "Lt. Surge", 416),
    ((1, 2, 3), "Erika", 417), ((1, 2, 3, 4), "Koga", 418),
    ((1, 2, 3, 4, 5), "Sabrina", 420),
    ((1, 2, 3, 4, 5, 6), "Blaine", 419),
    ((1, 2, 3, 4, 5, 6, 7), "Giovanni", 350),
    ((1, 3, 4, 5, 6, 7, 8), "Misty", 415),
])
def test_lowest_missing_badge_selects_leader(badges, name, trainer_id):
    result = review_module.next_opponent(snapshot(badges=badges), Trainers(), _tables())
    assert (result["name"], result["trainer_id"]) == (name, trainer_id)


@pytest.mark.parametrize("flags,reason", [
    ((1208, 1209, 1210, 1211), "Champion variant unverified"),
    ((1208, 1209, 1210, 1211, 1212), "all League opponents defeated"),
])
def test_champion_is_never_guessed(flags, reason):
    assert review_module.next_opponent(snapshot(flags=flags), Trainers(), _tables()) == {
        "unknown": reason,
    }


def test_roster_is_bounded_and_contains_no_nicknames():
    result = review_module.next_opponent(snapshot(), Trainers(20), _tables())
    assert result["party"] == [["Species1", 55, "Normal"]] * 6
    assert len(json.dumps(result)) < 400


@pytest.mark.parametrize("failure", [OSError, ValueError, RuntimeError])
def test_flag_read_failure_does_not_break_center_frame(monkeypatch, failure):
    class BrokenFlags:
        def is_set(self, flag):
            raise failure("synthetic read failure")

    monkeypatch.setattr(review_module, "_trainer_table_from_rom", lambda path: Trainers())
    ctx = _ctx()
    snap = ctx.snapshot.model_copy(update={"player": N(badges=tuple(range(1, 9))),
                                           "flags": BrokenFlags()})
    result = review_module.team_review(replace(ctx, snapshot=snap), _tables())
    assert "unknown" in result["next_opponent"]
    assert result["party"]["members"]


@pytest.mark.parametrize("missing", ["flags", "badges", "types", "party"])
def test_missing_source_never_claims_verified(missing):
    snap, trainers, tables = snapshot(), Trainers(), _tables()
    if missing == "flags":
        snap.flags = None
    elif missing == "badges":
        snap.player.badges = None
    elif missing == "types":
        tables = None
    else:
        trainers = None
    assert "unknown" in review_module.next_opponent(snap, trainers, tables)


def test_verified_opponent_reaches_center_and_pc_frames(monkeypatch):
    from pokegent.actions.menu.system_flow import build_pc
    from pokegent.actions.menu.system_flow.evidence import Verdict
    from pokegent.actions.menu.system_flow.policy import SystemFlowOptions

    monkeypatch.setattr(review_module, "_trainer_table_from_rom", lambda path: Trainers())
    ctx = _ctx()
    snap = ctx.snapshot.model_copy(update={"player": snapshot().player, "flags": FlagSet(),
                                           "storage": None})
    ctx = replace(ctx, snapshot=snap)
    center = FieldBuilder(tables=_tables()).build(ctx)
    expected = {"name": "Lorelei", "trainer_id": 410, "source": "flags",
                "confidence": "verified", "party": [["Species1", 55, "Normal"]]}
    delivered = to_system_one_payload(_frame(center))["state"]["team_review"]
    assert delivered["next_opponent"] == expected
    for menu in ("pc_menu", "pc_storage"):
        pc = build_pc.pc_main(ctx, snap, Verdict("pc.main", .95, evidence={"menu": menu}),
                              SystemFlowOptions(tables=_tables()))
        assert pc.context["team_review"]["next_opponent"] == expected


def test_unreadable_rom_is_unknown_via_existing_read_boundary(monkeypatch):
    monkeypatch.setenv("FIRERED_ROM_PATH", "/nonexistent/pokegent-synthetic.gba")
    result = review_module.team_review(_ctx(), _tables())
    assert result["next_opponent"] == {"unknown": "opponent data unreadable"}
    assert "next_opponent" in result["unknown"]


def test_unreadable_profile_is_unknown_via_existing_read_boundary(monkeypatch):
    from pokegent.games.gen3.firered.rom.rom_data import ProfileError

    def unreadable(path):
        raise ProfileError("synthetic unreadable profile")

    monkeypatch.setattr(review_module, "_trainer_table_from_rom", unreadable)
    result = review_module.team_review(_ctx(), _tables())
    assert result["next_opponent"] == {"unknown": "opponent data unreadable"}
    assert "next_opponent" in result["unknown"]


@pytest.mark.skipif(not os.environ.get("POKEGENT_LOCAL_DATA_DIR"),
                    reason="requires private local ROM data")
def test_local_rom_leader_bindings():
    from pokegent.games.gen3.mechanics.next_opponent import (
        GYM_TRAINERS,
        _trainer_table_from_rom,
    )

    path = os.environ.get("FIRERED_ROM_PATH")
    if not path:
        pytest.skip("FIRERED_ROM_PATH is required for private ROM verification")
    table = _trainer_table_from_rom(path)
    for name, trainer_id in GYM_TRAINERS:
        actual_id, class_name, actual_name = table.metadata(trainer_id)
        assert actual_id == trainer_id and class_name.upper() == "LEADER"
        assert actual_name.replace(".", "").upper() == name.replace(".", "").upper()
        assert 1 <= len(table.party(trainer_id).members) <= 6


def test_league_rematch_flag_is_unknown_not_first_challenge_roster():
    result = review_module.next_opponent(snapshot(flags=(0x844,)), Trainers(), _tables())
    assert result == {"unknown": "League rematch roster unverified"}
