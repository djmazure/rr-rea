# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P2.45 — a decimated window is complete when the trigger lag wraps the
write pointer, in a geometry where the narrow lag is wider than the pointer.

Geometry: G_SAMPLE_W = 488, G_DEPTH = 64, G_TRIG_CONDS = 4 (default). The
trigger pipeline is ceil(488 / 8) + clog2(4) = 63 stages, so C_PTR_W = 6 and
C_PF_K = clog2(63 + 2) = 7: the narrow lag the FSM computes at the fire edge
for its window-full compare is one bit WIDER than the pointer. PRETRIG = 0 and
POSTTRIG = 5 pass the overflow check (0 + max(5, 63) < 64).

With decimation (exact count) the window is the trigger cell plus POSTTRIG
cells. The lag across a fire edge is the number of cells stored between the
trigger sample and the fire (here 1 or 2, one store every DECIM + 1 = 41
cycles over 63 pipeline cycles). When the trigger is tagged at pointer 63 and
the next store wraps the pointer to 0, a 7-bit subtract of 6-bit pointers
reads that small lag as 64 + lag, so the window-full compare saw a full
window at the fire edge and the capture ended with POSTTRIG cells missing.
The FSM's own sim-only guard p_post_full_equiv (REA-P2.11) names that
divergence when it happens.

Both tests assert hard-coded window ends. The control (tag at pointer 10, no
wrap) proves the harness measures the window; the corner (tag at pointer 63)
is the defect.

Run via:  rr sim run test_rea_capture_fsm_lag_wrap_p2_45
"""

from __future__ import annotations

import sys as _sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge

_tb = str(Path(__file__).resolve().parent)
if _tb not in _sys.path:
    _sys.path.insert(0, _tb)
del _tb

from engine.simulation import run_simulation  # noqa: E402
from sdk.cocotb_helpers import requires  # noqa: E402

SAMPLE_W = 488
DEPTH = 64
GENERICS = {"G_SAMPLE_W": SAMPLE_W, "G_DEPTH": DEPTH}
_RTL_DIR = str(Path(__file__).resolve().parents[3] / "rtl")

DECIM = 40  # one store every 41 cycles
PRETRIG, POSTTRIG = 0, 5
# For the fire-edge store test: with DECIM = 1 about 31 cells are stored while
# the 63-stage pipeline catches up, so POSTTRIG must exceed that lag for the
# fire edge's own store to decide the window end (0 + max(40, 63) < 64).
POSTTRIG_FIRE_STORE = 40
TRIG = (1 << (SAMPLE_W - 1)) | 0xA5C3
MASK = (1 << SAMPLE_W) - 1
NO_MATCH = 0
# Arm -> pointer 63 is ~63 stores of 41 cycles; the window after it is ~63
# pipeline cycles plus POSTTRIG stores. Generous, bounded.
MAX_CYCLES = 8000


def main() -> None:
    run_simulation(
        top_level="rr_rea_capture_fsm",
        module=Path(__file__).stem,
        custom_libraries={
            "work": [
                f"{_RTL_DIR}/rr_rea_pkg.vhd",
                f"{_RTL_DIR}/rr_rea_capture_fsm.vhd",
            ],
        },
        generics=GENERICS,
        waves=False,
        simulator="nvc",
    )


def _set_if_present(dut, name: str, value: int) -> None:
    if hasattr(dut, name):
        getattr(dut, name).value = value


async def _reset(dut, decim: int, posttrig: int, qual_enable: int = 0) -> None:
    dut.sample_rst_i.value = 1
    dut.probe_i.value = NO_MATCH
    dut.arm_pulse_i.value = 0
    dut.reset_pulse_i.value = 0
    dut.trigger_i.value = 0
    dut.pretrig_len_i.value = PRETRIG
    dut.posttrig_len_i.value = posttrig
    dut.trig_value_i.value = TRIG
    dut.trig_mask_i.value = MASK
    dut.trig_mode_i.value = 0
    dut.decim_ratio_i.value = decim
    _set_if_present(dut, "seq_enable_i", 0)
    _set_if_present(dut, "array_enable_i", 0)
    _set_if_present(dut, "ext_trigger_i", 0)
    _set_if_present(dut, "ext_enable_i", 0)
    _set_if_present(dut, "ext_and_i", 0)
    # A qualifier enabled with no valid slot passes every sample (AND over no
    # slots), so qual_enable gives exact counting with a store every cycle.
    _set_if_present(dut, "qual_enable_i", qual_enable)
    _set_if_present(dut, "qual_or_i", 0)
    _set_if_present(dut, "qual_valid_i", 0)
    await ClockCycles(dut.sample_clk_i, 4)
    dut.sample_rst_i.value = 0
    await ClockCycles(dut.sample_clk_i, 1)


async def _capture_tagged_at(
    dut, tag_ptr: int, decim: int = DECIM, delay: int = 0,
    posttrig: int = POSTTRIG, qual_enable: int = 0,
) -> tuple[int, list[int], int, int]:
    """Arm; once wr_ptr first reads tag_ptr, wait `delay` cycles, present the
    trigger value for one cycle, and run to done. Returns (trig_ptr, addresses
    written from the trigger cycle on, in order, and whether a store happened
    on the fire edge itself, and how many clock edges after the edge that
    wrote the last cell done_o first reads 1)."""
    # Leave any ReadOnly phase a previous capture ended in before driving.
    await RisingEdge(dut.sample_clk_i)
    await _reset(dut, decim, posttrig, qual_enable)

    dut.arm_pulse_i.value = 1
    await RisingEdge(dut.sample_clk_i)
    dut.arm_pulse_i.value = 0

    tagged = False
    present_next = False
    countdown = -1
    we_before = 0
    store_at_fire = -1
    writes_from_tag: list[int] = []
    last_write_edge = -1
    for edge in range(MAX_CYCLES):
        await RisingEdge(dut.sample_clk_i)
        dut.probe_i.value = TRIG if present_next else NO_MATCH
        if present_next:
            tagged = True
        present_next = False
        await ReadOnly()
        # The fire edge is the one after which triggered_o first reads 1; a
        # store on that edge is the dpram_we_o seen just before it.
        if store_at_fire < 0 and int(dut.triggered_o.value) == 1:
            store_at_fire = we_before
        # A write enable seen now is written on the next edge.
        we_before = int(dut.dpram_we_o.value)
        if tagged and int(dut.done_o.value) == 1:
            return (int(dut.trig_ptr_o.value), writes_from_tag, store_at_fire,
                    edge - last_write_edge)
        if tagged and we_before == 1:
            writes_from_tag.append(int(dut.dpram_addr_o.value))
            last_write_edge = edge + 1
        if not tagged and countdown < 0 and int(dut.wr_ptr_o.value) == tag_ptr:
            countdown = delay
        if countdown == 0:
            present_next = True
        if countdown >= 0:
            countdown -= 1
    raise AssertionError(
        f"no done within {MAX_CYCLES} cycles (tag at pointer {tag_ptr}, "
        f"tagged={tagged}, writes after tag={writes_from_tag})")


@cocotb.test()
@requires("REA-REQ-501", "REA-REQ-960")
async def test_control_a_decimated_window_without_a_wrap_is_complete(dut):
    cocotb.start_soon(Clock(dut.sample_clk_i, 8.0, unit="ns").start())
    trig_ptr, writes, _, done_after = await _capture_tagged_at(dut, 10)

    assert trig_ptr == 10, f"trigger cell at {trig_ptr}, expected 10"
    assert writes[-1] == 15, (
        f"window ended at address {writes[-1]}, expected 15 (trigger cell 10 "
        f"+ POSTTRIG 5); writes from the trigger cycle on: {writes}")
    assert writes == [10, 11, 12, 13, 14, 15], writes
    assert done_after == 1, (
        f"done rose {done_after} edge(s) after the last write, expected 1 "
        "(SPEC: done rises on the cycle after the last cell is written)")


@cocotb.test()
@requires("REA-REQ-501", "REA-REQ-960")
async def test_a_decimated_window_whose_lag_wraps_the_pointer_is_complete(dut):
    cocotb.start_soon(Clock(dut.sample_clk_i, 8.0, unit="ns").start())
    trig_ptr, writes, _, done_after = await _capture_tagged_at(dut, 63)

    assert trig_ptr == 63, f"trigger cell at {trig_ptr}, expected 63"
    assert writes[-1] == 4, (
        f"window ended at address {writes[-1]}, expected 4 (trigger cell 63 "
        f"+ POSTTRIG 5, wrapping); writes from the trigger cycle on: {writes}. "
        "A short window here means the fire-edge lag was read as 64 + lag.")
    assert writes == [63, 0, 1, 2, 3, 4], writes
    assert done_after == 1, (
        f"done rose {done_after} edge(s) after the last write, expected 1")


@cocotb.test()
@requires("REA-REQ-955", "REA-REQ-960")
async def test_a_fire_edge_that_stores_counts_its_own_cell_exactly_once(dut):
    """T2 rv-03d60ff2e6 F3: with DECIM = 1 (a store every 2 cycles) the fire
    edge stores or not depending on the trigger's phase. The two phases are
    run back to back; between them the fire edge must store once and not
    store once, and both windows must be exactly the trigger cell plus
    POSTTRIG (40, above the ~31-cell lag) consecutive cells. Dropping the fire edge's own store from the
    exact count would add one cell after POSTTRIG."""
    cocotb.start_soon(Clock(dut.sample_clk_i, 8.0, unit="ns").start())
    seen_store_at_fire = set()
    for delay in (0, 1):
        trig_ptr, writes, store_at_fire, done_after = await _capture_tagged_at(
            dut, 10, decim=1, delay=delay, posttrig=POSTTRIG_FIRE_STORE)
        seen_store_at_fire.add(store_at_fire)
        assert trig_ptr in (10, 11), (
            f"delay {delay}: trigger cell at {trig_ptr}, expected 10 or 11")
        assert len(writes) == 41, (
            f"delay {delay}: {len(writes)} cells written from the trigger "
            f"cycle on, expected 41 (trigger cell + POSTTRIG 40); "
            f"writes {writes}, store on the fire edge {store_at_fire}")
        assert writes == [(trig_ptr + i) % DEPTH for i in range(41)], (
            f"delay {delay}: writes {writes} are not the 41 cells "
            f"from the trigger cell {trig_ptr} on")
        assert done_after == 1, (
            f"delay {delay}: done rose {done_after} edge(s) after the last "
            "write, expected 1")
    assert seen_store_at_fire == {0, 1}, (
        f"the two phases gave store-on-fire-edge {seen_store_at_fire}; the "
        "test must cover a fire edge that stores and one that does not")


if __name__ == "__main__":
    main()
