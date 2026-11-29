# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P2.37 — pretrigger hold-off through rr_rea_top's JTAG door
(REA-REQ-981, REA-REQ-982).

The field defect (2026-11-22): an edge-trigger capture armed with PRETRIG 3000
took its trigger 964 samples after the arm. The core accepted it, the host got
2060 samples instead of 4096 with exit 0, and the event the caller wanted in
the pre-trigger history (the opposite edge of a window) was not in it. On a
repeating signal that happens at a random arm phase, so it reads as an
intermittent instrument fault.

These tests drive the path a host uses: register writes over JTAG, CTRL arm,
the probe, and the window read back from START_PTR. The core under test is
configured the way every existing host configures it (TRIG_MODE written whole,
bit[9] left 0), so the hold-off is tested at its default.

Oracles are the testbench's own record of what it put on probe_i: a 10-bit
counter (bit 10 always set, so a cell the probe drove is never 0) and a marker
bit 11 the edge trigger watches, raised at sample counts the testbench chose.
"""

from __future__ import annotations

import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

_SIM_ROOT = str(Path(__file__).resolve().parents[2])
if _SIM_ROOT not in sys.path:
    sys.path.insert(0, _SIM_ROOT)

from test_rea_top import _jtag_read, _jtag_write, _reset  # noqa: E402

from engine.simulation import run_simulation  # noqa: E402
from sdk.cocotb_helpers import requires  # noqa: E402

DEPTH = 1024
GENERICS = {
    "G_SAMPLE_W": 12,
    "G_DEPTH": DEPTH,
    "G_TIMESTAMP_W": 0,
    "G_NUM_CHAN": 1,
}
_RTL_DIR = Path(__file__).resolve().parents[3] / "rtl"
_FIX = Path(__file__).resolve().parent / "fixtures"

ADDR_VERSION = 0x00
ADDR_CTRL = 0x04
ADDR_STATUS = 0x08
ADDR_PRETRIG = 0x14
ADDR_POSTTRIG = 0x18
ADDR_TRIG_MODE = 0x20
ADDR_TRIG_VALUE = 0x24
ADDR_TRIG_MASK = 0x28
ADDR_START_PTR = 0xC8
ADDR_PRETRIG_VALID = 0xF0
ADDR_DATA_BASE = 0x100

CTRL_ARM = 1 << 0
CTRL_RESET = 1 << 1
CTRL_FORCE_TRIG = 1 << 2
ARMED, TRIGGERED, DONE = 1 << 0, 1 << 1, 1 << 2
FORCED = 1 << 9
STATUS_CAPTURE_BITS = ARMED | TRIGGERED | DONE | FORCED

# TRIG_MODE: value_match[0], op nibble [7:4] (4 = RISE), no_holdoff [9].
TRIG_MODE_EQ = 0x001
TRIG_MODE_RISE = 0x041
NO_HOLDOFF = 1 << 9

VERSION_V0_21 = 0x52454115          # the tier that advertises bit[9]

MARKER = 0x800                      # probe bit 11, the edge the trigger watches
STALE = 0x3EE                       # bit 10 clear: never a counter cell

TCK_NS = 25.0
SAMPLE_NS = 100.0                   # one JTAG write is ~13 sample cycles
# The arm (or force) lands in the capture FSM at most 8 sample cycles after
# its CTRL Update-DR edge: rr_rea_pulse_xfer is a 2-flop sync plus an edge
# flop, and the FSM acts on the next edge (FORCE_LAND_MAX in the P2.28 test).

PRETRIG, POSTTRIG = 48, 16
# Marker A rises 16 samples after the arm write, so 8..16 samples after the
# arm lands: inside the first PRETRIG samples, it must be IGNORED. Marker B
# rises 60 samples after the write, 52..60 after the arm lands: past the fill,
# it must be TAKEN. B - A = 44 < PRETRIG, so A's rising edge is inside B's
# pre-trigger window: the event the field capture lost.
A_AT, B_AT, MARKER_LEN = 16, 60, 4


def main() -> None:
    run_simulation(
        top_level="rr_rea_top",
        module=Path(__file__).stem,
        custom_libraries={
            "work": [
                str(_RTL_DIR / "rr_rea_pkg.vhd"),
                str(_FIX / "rr_rea_build_id_stub.vhd"),
                str(_RTL_DIR / "rr_rea_dpram.vhd"),
                str(_RTL_DIR / "rr_rea_capture_fsm.vhd"),
                str(_RTL_DIR / "rr_rea_regbank.vhd"),
                str(_RTL_DIR / "rr_rea_cdc.vhd"),
                str(_RTL_DIR / "rr_rea_pulse_xfer.vhd"),
                str(_RTL_DIR / "rr_rea_jtag_iface.vhd"),
                str(_RTL_DIR / "rr_rea_crc_sweep.vhd"),
                str(_RTL_DIR / "rr_rea_fill_fsm.vhd"),
                str(_RTL_DIR / "rr_rea_trust_core.vhd"),
                str(_RTL_DIR / "rr_rea_axis_window.vhd"),
                str(_RTL_DIR / "rr_rea_top.vhd"),
            ],
        },
        generics=GENERICS,
        waves=False,
        simulator="nvc",
    )


class Probe:
    """Drives probe_i on the falling sample edge: STALE while `stale` is set,
    else word(count) with MARKER raised on the counts in `marked`. Pulses
    trigger_i for one cycle on the counts in `trig_in_at`."""

    def __init__(self, dut) -> None:
        self.dut = dut
        self.count = 0
        self.stale = False
        self.marked: set[int] = set()
        self.trig_in_at: set[int] = set()

    @staticmethod
    def word(count: int, marked: bool = False) -> int:
        return (MARKER if marked else 0) | 0x400 | (count & 0x3FF)

    def mark(self, start: int, length: int = MARKER_LEN) -> None:
        self.marked.update(range(start, start + length))

    async def run(self) -> None:
        dut = self.dut
        while True:
            await FallingEdge(dut.sample_clk_i)
            if self.stale:
                dut.probe_i.value = STALE
            else:
                dut.probe_i.value = self.word(self.count, self.count in self.marked)
            dut.trigger_i.value = 1 if self.count in self.trig_in_at else 0
            self.count += 1


async def _start(dut) -> Probe:
    cocotb.start_soon(Clock(dut.sample_clk_i, SAMPLE_NS, unit="ns").start())
    cocotb.start_soon(Clock(dut.tck_i, TCK_NS, unit="ns").start())
    dut.trigger_i.value = 0
    await _reset(dut)
    probe = Probe(dut)
    cocotb.start_soon(probe.run())
    return probe


async def _status(dut) -> int:
    return await _jtag_read(dut, ADDR_STATUS)


async def _configure(dut, trig_mode: int, value: int, mask: int,
                     pretrig: int = PRETRIG) -> None:
    await _jtag_write(dut, ADDR_PRETRIG, pretrig)
    await _jtag_write(dut, ADDR_POSTTRIG, POSTTRIG)
    await _jtag_write(dut, ADDR_TRIG_MODE, trig_mode)
    await _jtag_write(dut, ADDR_TRIG_VALUE, value)
    await _jtag_write(dut, ADDR_TRIG_MASK, mask)


async def _wait_done(dut, req: str, polls: int = 200) -> int:
    status = 0
    for _ in range(polls):
        status = await _status(dut)
        if status & DONE:
            return status
        await ClockCycles(dut.tck_i, 4)
    raise AssertionError(f"{req}: capture never reached DONE (STATUS=0x{status:03X})")


async def _freeze_stale_ring(dut, probe: Probe) -> None:
    """Fill the ring with STALE and freeze it with a forced capture, so the
    cells the capture under test writes after its arm are countable."""
    probe.stale = True
    await _configure(dut, TRIG_MODE_EQ | NO_HOLDOFF, value=0x000, mask=0xFFF)
    await ClockCycles(dut.sample_clk_i, 2 * DEPTH)
    await _jtag_write(dut, ADDR_CTRL, CTRL_ARM)
    await _jtag_write(dut, ADDR_CTRL, CTRL_FORCE_TRIG)
    await _wait_done(dut, "setup")
    probe.stale = False


async def _arm(dut, probe: Probe) -> int:
    """Write CTRL arm; return the probe count at its Update-DR edge."""
    await _jtag_write(dut, ADDR_CTRL, CTRL_ARM)
    return probe.count


async def _window(dut) -> tuple[list[int], int, int]:
    start = await _jtag_read(dut, ADDR_START_PTR) & (DEPTH - 1)
    cells = [
        await _jtag_read(dut, ADDR_DATA_BASE + 4 * ((start + i) % DEPTH)) & 0xFFF
        for i in range(PRETRIG + 1 + POSTTRIG)
    ]
    return cells, await _jtag_read(dut, ADDR_PRETRIG_VALID), await _status(dut)


def _counter_gaps(cells: list[int]) -> list[int]:
    return [i for i in range(1, len(cells))
            if (cells[i] - cells[i - 1]) & 0x3FF != 1]


@cocotb.test()
@requires("REA-REQ-981")
async def test_rea_req_981_edge_in_fill_ignored_next_taken_with_full_pretrig(dut):
    """Default TRIG_MODE (bit[9] = 0). A rising marker edge inside the first
    PRETRIG samples after the arm is ignored; the next one is the trigger cell
    and has exactly PRETRIG post-arm samples before it, which include the
    ignored edge (the history the field capture lost)."""
    req = "REA-REQ-981"
    probe = await _start(dut)
    await _freeze_stale_ring(dut, probe)
    await _configure(dut, TRIG_MODE_RISE, value=MARKER, mask=MARKER)

    arm_at = await _arm(dut, probe)
    a_at, b_at = arm_at + A_AT, arm_at + B_AT
    probe.mark(a_at)
    probe.mark(b_at)
    await _wait_done(dut, req)
    cells, pretrig_valid, status = await _window(dut)

    trigger_cell = cells[PRETRIG]
    assert trigger_cell == Probe.word(b_at, marked=True), (
        f"{req}: trigger accepted before the pretrigger window filled: the "
        f"trigger cell is 0x{trigger_cell:03X}, want marker B "
        f"0x{Probe.word(b_at, marked=True):03X} (52..60 samples after the arm); "
        f"marker A 0x{Probe.word(a_at, marked=True):03X} rose 8..16 samples "
        f"after the arm, inside PRETRIG={PRETRIG}, and must be ignored. "
        f"PRETRIG_VALID={pretrig_valid}")
    assert pretrig_valid == PRETRIG, (
        f"{req}: PRETRIG_VALID={pretrig_valid}, want {PRETRIG}: the trigger "
        "cell must have the whole pre-trigger window before it")
    assert status & STATUS_CAPTURE_BITS == TRIGGERED | DONE, (
        f"{req}: STATUS=0x{status:03X}, want triggered|done, not forced")
    assert STALE not in cells and not _counter_gaps(cells), (
        f"{req}: the window is not PRETRIG+1+POSTTRIG contiguous post-arm "
        f"samples: {[hex(c) for c in cells]}")
    a_index = PRETRIG - (B_AT - A_AT)
    assert cells[a_index] == Probe.word(a_at, marked=True) and not (
            cells[a_index - 1] & MARKER), (
        f"{req}: the ignored rising edge of marker A should sit at pre-trigger "
        f"index {a_index}: {[hex(c) for c in cells]}")


@cocotb.test()
@requires("REA-REQ-982")
async def test_rea_req_982_no_holdoff_bit_takes_the_early_edge(dut):
    """TRIG_MODE bit[9] = 1 restores the pre-v0.21 behaviour: the edge inside
    the fill is taken, and PRETRIG_VALID counts only the post-arm cells before
    it, so a host can still see that the window is short."""
    req = "REA-REQ-982"
    probe = await _start(dut)
    await _freeze_stale_ring(dut, probe)
    await _configure(dut, TRIG_MODE_RISE | NO_HOLDOFF, value=MARKER, mask=MARKER)

    arm_at = await _arm(dut, probe)
    a_at, b_at = arm_at + A_AT, arm_at + B_AT
    probe.mark(a_at)
    probe.mark(b_at)
    await _wait_done(dut, req)
    cells, pretrig_valid, _status_word = await _window(dut)

    assert cells[PRETRIG] == Probe.word(a_at, marked=True), (
        f"{req}: with TRIG_MODE bit[9] set the trigger cell is "
        f"0x{cells[PRETRIG]:03X}, want marker A "
        f"0x{Probe.word(a_at, marked=True):03X}: bit[9] must disable the hold-off")
    fresh = [i for i, cell in enumerate(cells[:PRETRIG]) if cell != STALE]
    assert fresh and fresh == list(range(fresh[0], PRETRIG)), (
        f"{req}: STALE and post-arm cells interleave: {[hex(c) for c in cells]}")
    assert pretrig_valid == len(fresh) and pretrig_valid < PRETRIG, (
        f"{req}: PRETRIG_VALID={pretrig_valid}, want the {len(fresh)} post-arm "
        f"cells before the early trigger (< PRETRIG={PRETRIG})")


@cocotb.test()
@requires("REA-REQ-981")
async def test_rea_req_981_force_in_fill_not_taken_before_filled(dut):
    """A force that lands early in a long fill (PRETRIG = 400 samples, 40 us)
    leaves the core armed and untriggered while the fill is still running."""
    req = "REA-REQ-981"
    pretrig = 400
    probe = await _start(dut)
    await _freeze_stale_ring(dut, probe)
    await _configure(dut, TRIG_MODE_EQ, value=0x000, mask=0xFFF, pretrig=pretrig)

    arm_at = await _arm(dut, probe)
    await _jtag_write(dut, ADDR_CTRL, CTRL_FORCE_TRIG)  # lands ~13 samples in
    status = await _status(dut)                          # ~30 samples in
    after = probe.count - arm_at
    assert status & STATUS_CAPTURE_BITS == ARMED, (
        f"{req}: force taken before the pretrigger window filled: STATUS="
        f"0x{status:03X} about {after} samples into a {pretrig}-sample fill, "
        "want armed only")


@cocotb.test()
@requires("REA-REQ-981")
async def test_rea_req_981_force_in_fill_still_completes(dut):
    """A force that lands during the fill is held, not dropped: the capture
    completes as a forced capture without a second command."""
    req = "REA-REQ-981"
    probe = await _start(dut)
    await _freeze_stale_ring(dut, probe)
    await _configure(dut, TRIG_MODE_EQ, value=0x000, mask=0xFFF)   # never matches

    await _arm(dut, probe)
    await _jtag_write(dut, ADDR_CTRL, CTRL_FORCE_TRIG)  # lands ~13 samples in
    try:
        status = await _wait_done(dut, req)
    except AssertionError as err:
        raise AssertionError(
            f"{req}: force in the fill was dropped, the capture never "
            f"completed: {err}") from None
    assert status & STATUS_CAPTURE_BITS == TRIGGERED | DONE | FORCED, (
        f"{req}: force in the fill was dropped: STATUS=0x{status:03X}, want "
        "triggered|done|forced")


@cocotb.test()
@requires("REA-REQ-981")
async def test_rea_req_981_force_in_fill_is_held_until_filled(dut):
    """A force that lands during the fill is held, not dropped and not taken
    early: the capture completes, STATUS reads forced, and every one of the
    PRETRIG cells before the trigger cell was written after the arm."""
    req = "REA-REQ-981"
    probe = await _start(dut)
    await _freeze_stale_ring(dut, probe)
    await _configure(dut, TRIG_MODE_EQ, value=0x000, mask=0xFFF)   # never matches

    await _arm(dut, probe)
    await _jtag_write(dut, ADDR_CTRL, CTRL_FORCE_TRIG)  # lands ~13 samples in
    await _wait_done(dut, req)
    cells, pretrig_valid, status = await _window(dut)

    assert status & STATUS_CAPTURE_BITS == TRIGGERED | DONE | FORCED, (
        f"{req}: STATUS=0x{status:03X} after the held force, want "
        "triggered|done|forced")
    assert STALE not in cells[:PRETRIG + 1], (
        f"{req}: force taken before the pretrigger window filled: the "
        f"pre-trigger window holds STALE pre-arm cells: {[hex(c) for c in cells]}")
    assert pretrig_valid == PRETRIG and not _counter_gaps(cells), (
        f"{req}: PRETRIG_VALID={pretrig_valid}, want {PRETRIG}, over a "
        f"contiguous window: {[hex(c) for c in cells]}")


@cocotb.test()
@requires("REA-REQ-981")
async def test_rea_req_981_trigger_i_in_fill_is_ignored(dut):
    """A cross-core trigger_i pulse during the fill is ignored; the next one is
    taken with the whole pre-trigger window before it."""
    req = "REA-REQ-981"
    probe = await _start(dut)
    await _freeze_stale_ring(dut, probe)
    await _configure(dut, TRIG_MODE_EQ, value=0x000, mask=0xFFF)   # never matches

    arm_at = await _arm(dut, probe)
    a_at, b_at = arm_at + A_AT, arm_at + B_AT
    probe.trig_in_at.update({a_at, b_at})
    await _wait_done(dut, req)
    cells, pretrig_valid, status = await _window(dut)

    lag = (cells[PRETRIG] - Probe.word(b_at)) & 0x3FF
    assert cells[PRETRIG] & 0x400 and lag <= 2, (
        f"{req}: trigger_i accepted before the pretrigger window filled: the "
        f"trigger cell is 0x{cells[PRETRIG]:03X}, want the sample of the second "
        f"pulse 0x{Probe.word(b_at):03X} (+<=2); the first pulse "
        f"0x{Probe.word(a_at):03X} came inside PRETRIG={PRETRIG}. "
        f"PRETRIG_VALID={pretrig_valid}")
    assert pretrig_valid == PRETRIG and STALE not in cells, (
        f"{req}: PRETRIG_VALID={pretrig_valid}, want {PRETRIG} post-arm cells "
        f"before the trigger: {[hex(c) for c in cells]}")
    assert status & STATUS_CAPTURE_BITS == TRIGGERED | DONE, (
        f"{req}: STATUS=0x{status:03X}, want triggered|done")


# A held force is discarded when the capture it was held for is abandoned
# (REA-REQ-981). The capture under test uses a pattern that never matches, so
# after the abandon nothing but a leaked force can trigger it. PRETRIG is long
# (400 samples, 40 us) so the force is still held when the abandon lands.
DISCARD_PRETRIG = 400


async def _held_force_then(dut, probe: Probe, req: str, abandon: list[int]) -> int:
    """Arm with a long fill, force inside it, then write the `abandon` CTRL
    words (re-arm, or soft reset then arm). Return STATUS read after the
    second capture's whole fill plus margin has been stored."""
    await _freeze_stale_ring(dut, probe)
    await _configure(dut, TRIG_MODE_EQ, value=0x000, mask=0xFFF,
                     pretrig=DISCARD_PRETRIG)                   # never matches
    await _arm(dut, probe)
    await _jtag_write(dut, ADDR_CTRL, CTRL_FORCE_TRIG)  # lands ~13 samples in
    version = await _jtag_read(dut, ADDR_VERSION)
    if version >= VERSION_V0_21:
        # Without the hold-off there is nothing held, and this test checks
        # only that a later capture is not forced.
        status = await _status(dut)
        assert status & STATUS_CAPTURE_BITS == ARMED, (
            f"{req}: precondition: the force should still be held ~40 samples "
            f"into a {DISCARD_PRETRIG}-sample fill, STATUS=0x{status:03X}")
    for word in abandon:
        await _jtag_write(dut, ADDR_CTRL, word)
    await ClockCycles(dut.sample_clk_i, DISCARD_PRETRIG + POSTTRIG + 200)
    return await _status(dut)


async def _still_takes_a_new_force(dut, req: str) -> None:
    await _jtag_write(dut, ADDR_CTRL, CTRL_FORCE_TRIG)
    status = await _wait_done(dut, req)
    assert status & STATUS_CAPTURE_BITS == TRIGGERED | DONE | FORCED, (
        f"{req}: a force after the fill should complete the capture, "
        f"STATUS=0x{status:03X}")


@cocotb.test()
@requires("REA-REQ-981")
async def test_rea_req_981_rearm_discards_held_force(dut):
    """Arm, force during the fill (held), re-arm before the fill completes.
    The new capture is not forced by the old command: it stays armed through
    its own fill and beyond, and still takes a new force."""
    req = "REA-REQ-981"
    probe = await _start(dut)
    status = await _held_force_then(dut, probe, req, [CTRL_ARM])
    assert status & STATUS_CAPTURE_BITS == ARMED, (
        f"{req}: a force held in the fill leaked into the next capture after "
        f"re-arm: STATUS=0x{status:03X} {DISCARD_PRETRIG + POSTTRIG + 200} "
        "samples after the re-arm with a never-matching pattern, want armed only")
    await _still_takes_a_new_force(dut, req)


@cocotb.test()
@requires("REA-REQ-981")
async def test_rea_req_981_soft_reset_discards_held_force(dut):
    """Arm, force during the fill (held), soft reset, arm again. The new
    capture is not forced by the old command. The next arm also discards a
    held force, so at the ports this goes red only when neither discard
    works."""
    req = "REA-REQ-981"
    probe = await _start(dut)
    status = await _held_force_then(dut, probe, req, [CTRL_RESET, CTRL_ARM])
    assert status & STATUS_CAPTURE_BITS == ARMED, (
        f"{req}: a force held in the fill leaked into the next capture after "
        f"soft reset: STATUS=0x{status:03X} {DISCARD_PRETRIG + POSTTRIG + 200} "
        "samples after the arm with a never-matching pattern, want armed only")
    await _still_takes_a_new_force(dut, req)


@cocotb.test()
@requires("REA-REQ-982")
async def test_rea_req_982_version_advertises_holdoff(dut):
    """FEATURES has no free bit, so VERSION carries the advertisement: a host
    sets TRIG_MODE bit[9] only on a core reading 0x52454115 or later, and
    reads the bit back."""
    req = "REA-REQ-982"
    await _start(dut)
    version = await _jtag_read(dut, ADDR_VERSION)
    assert version == VERSION_V0_21, (
        f"{req}: VERSION=0x{version:08X}, want 0x{VERSION_V0_21:08X}, the tier "
        "that advertises the pretrigger hold-off")
    await _jtag_write(dut, ADDR_TRIG_MODE, TRIG_MODE_RISE | NO_HOLDOFF)
    mode = await _jtag_read(dut, ADDR_TRIG_MODE)
    assert mode == TRIG_MODE_RISE | NO_HOLDOFF, (
        f"{req}: TRIG_MODE read back 0x{mode:08X}, want bit[9] kept")


if __name__ == "__main__":
    main()
