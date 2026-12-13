# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P2.45 — the fire-edge count at its carry boundary: lag + store = 64.

Same geometry as test_rea_capture_fsm_lag_wrap_p2_45 (G_SAMPLE_W 488,
G_DEPTH 64, 63-stage trigger pipeline, C_PTR_W 6, C_PF_K 7), with a qualifier
elaborated (G_QUAL_CONDS 1) and enabled with no valid slot: it passes every
sample, so the capture counts exactly while storing every cycle.

PRETRIG 0, POSTTRIG 63, trigger cell at pointer 63: 63 cells are stored while
the pipeline catches up and the fire edge stores one more, so the count loaded
at the fire edge is 64 = POSTTRIG + 1 and the window is full at once. The
window is [63, 0, 1, ..., 62]: 64 cells, then done.

Before 1.16.5 the window-full compare took the lag modulo 2^7 from 6-bit
pointers: (62 - 63) = 127, + 1 wraps to 0, so the window did NOT read full,
and the next store overwrote the trigger cell (T2 rv-cc58e5c56e F3). In
1.16.5 the lag is C_LAG_W = 6 bits plus a carry bit; dropping that carry bit
loads 0 and the FSM's p_fire_load_ref guard names it.

Run via:  rr sim run test_rea_capture_fsm_lag_carry_p2_45
"""

from __future__ import annotations

import sys as _sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock

_tb = str(Path(__file__).resolve().parent)
if _tb not in _sys.path:
    _sys.path.insert(0, _tb)
del _tb

from engine.simulation import run_simulation  # noqa: E402
from sdk.cocotb_helpers import requires  # noqa: E402
from test_rea_capture_fsm_lag_wrap_p2_45 import (  # noqa: E402
    DEPTH,
    SAMPLE_W,
    _capture_tagged_at,
)

GENERICS = {"G_SAMPLE_W": SAMPLE_W, "G_DEPTH": DEPTH, "G_QUAL_CONDS": 1}
_RTL_DIR = str(Path(__file__).resolve().parents[3] / "rtl")

POSTTRIG_CARRY = 63
# The stimulus is presented when wr_ptr_o reads this value. With a store every
# cycle and the qualifier's one-cycle store lag, that lands the trigger cell
# at pointer 63 (asserted below).
PRESENT_AT = 61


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


@cocotb.test()
@requires("REA-REQ-955", "REA-REQ-960")
async def test_a_full_window_at_the_count_carry_boundary_stops_at_64_cells(dut):
    cocotb.start_soon(Clock(dut.sample_clk_i, 8.0, unit="ns").start())
    trig_ptr, writes, _, done_after = await _capture_tagged_at(
        dut, PRESENT_AT, decim=0, posttrig=POSTTRIG_CARRY, qual_enable=1)

    assert trig_ptr == 63, f"trigger cell at {trig_ptr}, expected 63"
    # The qualifier stores each sample one cycle after it is on probe_i, so
    # the write in the cycle the trigger value is presented is the sample
    # before it: exactly one pre-trigger cell (62) leads the recorded writes.
    assert writes[:2] == [62, 63], (
        f"first writes {writes[:4]}, expected [62, 63]: the lagged "
        "pre-trigger cell, then the trigger cell")
    window = writes[1:]
    assert len(window) == 64, (
        f"{len(window)} cells written from the trigger cell on, expected 64 "
        f"(trigger cell + POSTTRIG 63); last writes {window[-4:]}. More than "
        "64 means the count wrapped and a store overwrote the trigger cell.")
    assert window == [63] + list(range(63)), window
    assert done_after == 1, (
        f"done rose {done_after} edge(s) after the last write, expected 1")


if __name__ == "__main__":
    main()
