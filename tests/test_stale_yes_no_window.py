"""A recycled yes/no window pair must not withhold every walk verb (live-0769).

live-0769 (Fuchsia City Pokémon Center 1F, 2026-12-13 04:17-04:33Z) soft-locked after the
nurse goodbye box. ``gWindows`` allocation outlives the box and the next menu reused the
slot, so ``sYesNoWindowId`` named an allocated window that also carried a consistent
two-entry ``sMenu`` while nothing was drawn. The field gate read that pair as "yes/no window
open" and withheld every walk verb, so the decider could only repeat a press nothing
consumed and the run gave up.

The owner is the fact that separates a live prompt from a recycled pair: a field script
yes/no is drawn by the field message box, so a read-and-False ``text.field_message_task``
means no box, hence no prompt and no menu, whatever the window structures still say.
``None`` (task name unresolved for the profile) never proves staleness, so a real prompt
whose task cannot be resolved still holds the gate.

Synthetic RAM only: no ROM, no save.
"""

from types import SimpleNamespace

import pytest
from test_field_start_menu_entry import _snap, _ui

from pokegent.actions.field import macros as M
from pokegent.games.gen3.firered.reader.ui_schemas import (
    SMenuInfo,
    YesNoInfo,
    stale_yes_no_window,
)


def _yes_no_ui(
    *,
    window_id=1,
    in_use=True,
    menu_window=1,
    menu_in_use=True,
    min_cursor=0,
    max_cursor=1,
    menu_present=True,
    task_active=None,
    message_task: bool | None = False,
):
    """An overworld frame whose ``sYesNoWindowId`` names ``window_id``."""
    ui = _ui()
    smenu = (
        SMenuInfo(
            left=1,
            top=1,
            cursor_pos=0,
            min_cursor_pos=min_cursor,
            max_cursor_pos=max_cursor,
            window_id=menu_window,
            font_id=1,
            option_width=1,
            option_height=1,
            columns=1,
            rows=2,
            window_in_use=menu_in_use,
            consistent=True,
        )
        if menu_present
        else None
    )
    prompt = YesNoInfo(
        window_id=window_id,
        window_in_use=in_use,
        task_active=task_active,
        input_ready=None,
        field_prompt_open=(task_active and in_use) if task_active is not None else None,
    )
    menu = ui.menu.model_copy(update={"yes_no": prompt, "menu": smenu})
    text = ui.text.model_copy(update={"field_message_task": message_task})
    field = ui.field.model_copy(update={"forced_movement": False})
    return ui.model_copy(update={"menu": menu, "text": text, "field": field})


def _obs(ui):
    return SimpleNamespace(
        snapshot=_snap(ui=ui),
        scene=SimpleNamespace(scene_id="field.free", busy=False),
    )


def test_recycled_pair_is_stale_and_serves_the_walk_verbs():
    ui = _yes_no_ui(message_task=False)

    assert stale_yes_no_window(ui) is True
    assert M._free_field_observation(_obs(ui)) is True


def test_drawn_prompt_still_withholds_the_walk_verbs():
    ui = _yes_no_ui(task_active=True, message_task=True)

    assert stale_yes_no_window(ui) is False
    assert M._free_field_observation(_obs(ui)) is False


def test_unresolvable_message_task_never_proves_staleness():
    ui = _yes_no_ui(task_active=True, message_task=None)

    assert stale_yes_no_window(ui) is False
    assert M._free_field_observation(_obs(ui)) is False


@pytest.mark.parametrize(
    "kwargs",
    [
        {"in_use": False},  # window released: nothing to withhold
        {"menu_window": 2},  # sMenu belongs to another window
        {"max_cursor": 2},  # not the two-entry prompt menu
        {"menu_present": False},  # no sMenu at all
    ],
)
def test_only_a_matching_allocated_two_entry_pair_can_be_stale(kwargs):
    assert stale_yes_no_window(_yes_no_ui(message_task=False, **kwargs)) is False
