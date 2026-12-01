"""The Fly region map loads for many frames; a restart inside it must wait, not escalate.

Live 2026-12-01 (live-0436/0437): the saved state sat in CB2_OpenRegionMap (0x080C0100,
printed as 'fn:0x080C0100'), no detector matched, three unknown streaks later the run
ended 'escalated (unknown_scene)'. live-0438 only survived because the map happened to finish
loading inside the settle window.
"""

from types import SimpleNamespace

from pokegent.actions.field.detect import CLAIMS, FieldDetector


def _snapshot(callback_name):
    ui = SimpleNamespace(
        main=SimpleNamespace(valid=True, callback2=SimpleNamespace(name=callback_name)),
        tasks=SimpleNamespace(valid=True, active=()),
    )
    return SimpleNamespace(ui=ui)


def _detector():
    spec = next(c for c in CLAIMS if c.scene_id == "menu.fly_map")
    return FieldDetector(spec)


def test_open_region_map_callback_is_a_busy_fly_map_load():
    result = _detector().detect(_snapshot("CB2_OpenRegionMap"))

    assert result is not None
    assert result.scene_id == "menu.fly_map"
    assert result.busy is True


def test_unrelated_callback_is_not_claimed():
    assert _detector().detect(_snapshot("CB2_Overworld")) is None


def test_open_region_map_symbol_is_in_the_firered_profile():
    from pokegent.games.gen3.firered.rom.rom_data import load_profiles

    names = {
        name for profile in load_profiles() for name in (getattr(profile, "symbols", None) or {})
    }
    assert "CB2_OpenRegionMap" in names
