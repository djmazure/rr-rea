# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P2.37 — the boot capture bypasses the pretrigger hold-off
(REA-REQ-981, REA-REQ-977).

MC ruling on the REA-P2.37 landing refusal: the hold-off applies only to the
trigger-condition matcher of a host-armed capture. A G_ARM_AT_RESET core's
boot event after reset deassertion still triggers its capture with whatever
pre-trigger has been stored, and PRETRIG_VALID reports that count, never a
silent short window.

The refused candidate (c62268c) applied the hold-off to the boot capture: with
G_RESET_PRETRIG = 8 a single boot-event match on sample 4 after reset left the
core armed (STATUS = 0x401) and the boot event was lost. Before REA-P2.37
(df3dd7c) the same stimulus completed.

The bench: TCK stopped through the boot (no host attached, zero register
writes), probe_i = 0x0FF while sample_rst_i is held, then 0x100 + n on the
n-th sample after release. The reset trigger is EQ on 0x104 over the full
mask, so the only match is sample 4. G_RESET_TRIG_MODE leaves bit[9] = 0
(hold-off ON for a host arm), which is the case the ruling covers.
"""

from __future__ import annotations

import sys as _sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge

_tb = str(Path(__file__).resolve().parent)
if _tb not in _sys.path:
    _sys.path.insert(0, _tb)
_sim = str(Path(__file__).resolve().parents[2])
if _sim not in _sys.path:
    _sys.path.insert(0, _sim)
del _tb, _sim

from engine.simulation import run_simulation  # noqa: E402
from sdk.cocotb_helpers import requires  # noqa: E402
from test_rea_storage_qual_top_p2_7 import _jtag_read  # noqa: E402

SAMPLE_W = 12
DEPTH = 64
RESET_PRETRIG = 8
RESET_POSTTRIG = 10
RESET_CAPTURE_LEN = 19
RESET_TRIG_MODE = 0x01          # value_match, op EQ, bit[9] no_holdoff = 0
BOOT_EVENT_AT = 4               # the n-th sample after release that matches
RESET_TRIG_VALUE = 0x104        # = 0x100 + BOOT_EVENT_AT
RESET_TRIG_MASK = 0xFFF
IN_RESET = 0x0FF                # probe_i while sample_rst_i is held

GENERICS = {
    "G_SAMPLE_W": SAMPLE_W,
    "G_DEPTH": DEPTH,
    "G_TIMESTAMP_W": 32,
    "G_NUM_CHAN": 1,
    "G_TRIG_CONDS": 4,
    "G_QUAL_CONDS": 0,
    "G_ARM_AT_RESET": True,
    "G_RESET_PRETRIG": RESET_PRETRIG,
    "G_RESET_POSTTRIG": RESET_POSTTRIG,
    "G_RESET_TRIG_MODE": RESET_TRIG_MODE,
    "G_RESET_TRIG_VALUE": RESET_TRIG_VALUE,
    "G_RESET_TRIG_MASK": RESET_TRIG_MASK,
    "G_RESET_DECIM": 0,
}

_RTL_DIR = Path(__file__).resolve().parents[3] / "rtl"
_FIX = Path(__file__).resolve().parent / "fixtures"

ADDR_STATUS = 0x08
ADDR_TRIG_MODE = 0x20
ADDR_START_PTR = 0xC8
ADDR_PRETRIG_VALID = 0xF0
ADDR_DATA_BASE = 0x100

STATUS_ARMED = 1 << 0
STATUS_TRIGGERED = 1 << 1
STATUS_DONE = 1 << 2
STATUS_CRC_VALID = 1 << 4
STATUS_FORCED = 1 << 9
STATUS_ARMED_AT_RESET = 1 << 10

# Hard-coded post-trigger half of the boot window: the trigger cell 0x104 at
# index RESET_PRETRIG, then 0x105..0x10E.
EXPECTED_TRIGGER_AND_POST = [0x104, 0x105, 0x106, 0x107, 0x108, 0x109,
                             0x10A, 0x10B, 0x10C, 0x10D, 0x10E]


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


@cocotb.test()
@requires("REA-REQ-981", "REA-REQ-977")
async def test_rea_req_981_boot_event_inside_fill_still_captured(dut):
    """A single boot-event match on sample 4 after reset, with
    G_RESET_PRETRIG = 8, completes the boot capture: the hold-off does not
    apply to it. PRETRIG_VALID reports the pre-trigger cells stored since
    reset (fewer than 8), and they are the samples 0x100.. before the event."""
    req = "REA-REQ-981"
    for sig in ("arst_i", "tck_i", "tdi_i", "capture_i", "shift_en_i",
                "update_i", "sel_i", "ext_trigger_i", "trigger_i"):
        getattr(dut, sig).value = 0
    dut.sample_rst_i.value = 1
    dut.probe_i.value = IN_RESET
    cocotb.start_soon(Clock(dut.sample_clk_i, 8.0, unit="ns").start())
    await ClockCycles(dut.sample_clk_i, 6)

    # Release reset and drive 0x100 + n on the n-th sample after it, TCK still
    # stopped. 0x104 (n = 4) is the only sample the reset trigger matches.
    await FallingEdge(dut.sample_clk_i)
    dut.sample_rst_i.value = 0
    trigger_pulses = 0
    for step in range(64):
        dut.probe_i.value = 0x100 + step
        await RisingEdge(dut.sample_clk_i)
        await ReadOnly()
        if int(dut.trigger_pulse_o.value) == 1:
            trigger_pulses += 1
        await FallingEdge(dut.sample_clk_i)
    dut.probe_i.value = 0xAAA
    await ClockCycles(dut.sample_clk_i, 600)   # CRC sweep and publication

    await FallingEdge(dut.sample_clk_i)
    cocotb.start_soon(Clock(dut.tck_i, 25.0, unit="ns").start())
    await ClockCycles(dut.tck_i, 6)

    status = await _jtag_read(dut, ADDR_STATUS)
    assert status & STATUS_DONE, (
        f"{req}: the boot capture must bypass the pretrigger hold-off: the "
        f"sole configured boot match on sample {BOOT_EVENT_AT} with "
        f"G_RESET_PRETRIG={RESET_PRETRIG} left STATUS=0x{status:03X}, want done "
        "(REA-REQ-977)")
    want = (STATUS_TRIGGERED | STATUS_DONE | STATUS_CRC_VALID
            | STATUS_ARMED_AT_RESET)
    assert status == want, (
        f"REA-REQ-977: STATUS=0x{status:08X}, want 0x{want:08X} "
        "(triggered|done|crc_valid|armed_at_reset, not armed or forced)")
    assert trigger_pulses == 1, (
        f"REA-REQ-977: {trigger_pulses} trigger_pulse_o pulses through the "
        "boot, want exactly 1 (the boot event)")
    mode = await _jtag_read(dut, ADDR_TRIG_MODE)
    assert mode == RESET_TRIG_MODE, (
        f"{req}: TRIG_MODE=0x{mode:03X}, want 0x{RESET_TRIG_MODE:03X}: the "
        "bypass must not come from bit[9] being set")

    pretrig_valid = await _jtag_read(dut, ADDR_PRETRIG_VALID)
    assert 0 < pretrig_valid <= BOOT_EVENT_AT, (
        f"{req}: PRETRIG_VALID={pretrig_valid}, want the 1..{BOOT_EVENT_AT} "
        "cells stored after reset before the boot event, reported, not "
        f"{RESET_PRETRIG}")

    start = await _jtag_read(dut, ADDR_START_PTR) & (DEPTH - 1)
    window = [
        await _jtag_read(dut, ADDR_DATA_BASE + 4 * ((start + i) % DEPTH)) & 0xFFF
        for i in range(RESET_CAPTURE_LEN)
    ]
    assert window[RESET_PRETRIG:] == EXPECTED_TRIGGER_AND_POST, (
        f"REA-REQ-977: trigger cell and post-trigger window "
        f"{[hex(c) for c in window[RESET_PRETRIG:]]}, want "
        f"{[hex(c) for c in EXPECTED_TRIGGER_AND_POST]}")
    reported = window[RESET_PRETRIG - pretrig_valid:RESET_PRETRIG]
    want_pre = [RESET_TRIG_VALUE - pretrig_valid + i for i in range(pretrig_valid)]
    assert reported == want_pre, (
        f"{req}: the {pretrig_valid} pre-trigger cells PRETRIG_VALID vouches "
        f"for are {[hex(c) for c in reported]}, want "
        f"{[hex(c) for c in want_pre]} (samples stored after reset)")


if __name__ == "__main__":
    main()
