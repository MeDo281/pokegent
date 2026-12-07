"""ROM-free controls for the legacy PyBoy wrapper; not native Gen 1 acceptance."""

from unittest.mock import MagicMock, call

import pytest

from pokegent.emulator import EmulatorError, InputRejected, MemoryAccessError, PyBoyEmulator


@pytest.fixture
def backend():
    emu = PyBoyEmulator()
    core = MagicMock()
    emu._pyboy = core
    return emu, core


def test_pyboy_press_holds_requested_frames_and_releases(backend):
    emu, core = backend
    emu.press("A", 3)
    assert core.mock_calls == [
        call.button_press("a"),
        call.tick(),
        call.tick(),
        call.tick(),
        call.button_release("a"),
    ]
    assert emu.frame_count == 3


def test_pyboy_releases_on_tick_error(backend):
    emu, core = backend
    core.tick.side_effect = [None, RuntimeError("synthetic tick failure")]
    with pytest.raises(RuntimeError, match="synthetic tick failure"):
        emu.press("b", 3)
    core.button_release.assert_called_once_with("b")
    assert emu.frame_count == 1


@pytest.mark.parametrize("button", ["l", "a b", "turbo", None, ["a", "b"]])
def test_pyboy_rejects_bad_single_buttons_before_input(backend, button):
    emu, core = backend
    with pytest.raises(InputRejected):
        emu.press(button)
    assert core.mock_calls == []


@pytest.mark.parametrize("frames", [0, -1, True, 1.5, "2", None])
def test_pyboy_rejects_bad_hold_before_input(backend, frames):
    emu, core = backend
    with pytest.raises(ValueError):
        emu.press("a", frames)
    assert core.mock_calls == []


def test_pyboy_reads_exact_little_endian_values_and_last_address(backend):
    emu, core = backend
    memory = bytearray(0x10000)
    memory[0xC100:0xC104] = b"\x01\x23\x45\x67"
    memory[0xFFFF] = 0xAB
    core.memory.__getitem__.side_effect = memory.__getitem__
    assert emu.read_u8(0xC100) == 1
    assert emu.read_u16(0xC100) == 0x2301
    assert emu.read_u32(0xC100) == 0x67452301
    assert emu.read_range(0xC100, 4) == bytes(memory[0xC100:0xC104])
    assert emu.read_u8(0xFFFF) == 0xAB
    assert emu.read_range(0x10000, 0) == b""


@pytest.mark.parametrize(
    "addr,size",
    [(-1, 1), (0, -1), (0xFFFF, 2), (0x10000, 1), (0x10001, 0),
     (True, 1), (0, False), (1.5, 1), (0, "1")],
)
def test_pyboy_rejects_out_of_range_before_memory_access(backend, addr, size):
    emu, core = backend
    with pytest.raises(MemoryAccessError):
        emu.read_range(addr, size)
    core.memory.__getitem__.assert_not_called()


@pytest.mark.parametrize("method,addr", [("read_u16", 0xFFFF), ("read_u32", 0xFFFD)])
def test_pyboy_scalar_read_cannot_cross_address_space(backend, method, addr):
    emu, core = backend
    with pytest.raises(MemoryAccessError):
        getattr(emu, method)(addr)
    core.memory.__getitem__.assert_not_called()


def test_pyboy_rejects_short_read(backend):
    emu, core = backend
    core.memory.__getitem__.return_value = [1]
    with pytest.raises(MemoryAccessError, match="short GB read"):
        emu.read_u16(0xC100)


def test_pyboy_unloaded_backend_refuses_nonempty_operations():
    emu = PyBoyEmulator()
    with pytest.raises(EmulatorError, match="not loaded"):
        emu.read_u8(0)
    with pytest.raises(EmulatorError, match="not loaded"):
        emu.press("a")
