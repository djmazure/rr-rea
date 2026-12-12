# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P2.42 — storage qualifier: the G_ARM_AT_RESET boot qualifier value AND
mask are back in the wide registers before the first sample after a WARM
sample_rst_i (rr_rea_capture_fsm directly, G_QUAL_CONDS = 1). A stale
qualifier can drop the trigger sample while the comparator fires (T2
rv-1939d91d7b), so the stored trigger cell and the post-trigger cells are
checked.

Boot: trigger 0x524 (full mask), qualifier slot 0 = upper nibble 0x5 (value
0x500 under mask 0xF00). Host: trigger 0x73C under mask 0x0FF, qualifier value
0x730 under mask 0xFF0. After the warm reset the boot event 0x524 and the
qualified 0x56X samples are stored only if the boot qualifier value and mask
are both back: the host value (0x730) or the host mask (0xFF0: 0x524 and 0x56X
have bits [7:4] != 0) drops them. See rea_boot_reload_bench.
"""

from __future__ import annotations

import sys as _sys
from pathlib import Path

import cocotb

_tb = str(Path(__file__).resolve().parent)
if _tb not in _sys.path:
    _sys.path.insert(0, _tb)
_sim = str(Path(__file__).resolve().parents[2])
if _sim not in _sys.path:
    _sys.path.insert(0, _sim)
del _tb, _sim

from engine.simulation import run_simulation  # noqa: E402
from sdk.cocotb_helpers import requires  # noqa: E402

import rea_boot_reload_bench as bench  # noqa: E402

# Qualifier slot 0: op=EQ (0), width=4 bits, lsb=8, value=0x5 (qualifies 0x5XX only).
RESET_QUAL_CFG = (0 << 24) | (4 << 16) | (8 << 8)

GENERICS = {
    "G_SAMPLE_W": 12,
    "G_DEPTH": bench.DEPTH,
    "G_TRIG_CONDS": 1,
    "G_QUAL_CONDS": 1,
    "G_ARM_AT_RESET": True,
    "G_RESET_PRETRIG": bench.BOOT_PRE,
    "G_RESET_POSTTRIG": bench.BOOT_POST,
    "G_RESET_TRIG_MODE": 0,          # legacy comparator, op EQ under mask
    "G_RESET_TRIG_VALUE": 0x524,
    "G_RESET_TRIG_MASK": 0xFFF,
    "G_RESET_QUAL_MODE": 1,          # C_QUAL_MODE_BIT_ENABLE
    "G_RESET_QUAL_CFG": RESET_QUAL_CFG,
    "G_RESET_QUAL_VAL": 0x5,
}


def _program(dut) -> None:
    dut.trig_value_i.value = 0x73C
    dut.trig_mask_i.value = 0x0FF
    dut.trig_mode_i.value = 0
    dut.qual_enable_i.value = 1
    dut.qual_or_i.value = 0
    dut.qual_values_i.value = 0x730
    dut.qual_masks_i.value = 0xFF0
    dut.qual_ops_i.value = 0
    dut.qual_valid_i.value = 1


CFG = {
    "program": _program,
    "boot_event": 0x524,
    "host_event": 0x73C,
    "idle": 0x731,                     # host-qualified, never a trigger
    # unqualified decoys interleaved with boot-qualified samples
    "after": lambda k: 0x0AA if k % 2 == 0 else 0x560 + k // 2,
    "expect_post": [0x560, 0x561, 0x562, 0x563],
    "accept_edge": 2,                  # the qualifier build stages the arm
}

_RTL_DIR = str(Path(__file__).resolve().parents[3] / "rtl")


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
@requires("REA-REQ-977")
async def test_boot_reload_after_a_one_edge_warm_reset(dut):
    await bench.boot_capture_after_warm_reset(dut, CFG, 1)


@cocotb.test()
@requires("REA-REQ-977")
async def test_boot_reload_after_a_two_edge_warm_reset(dut):
    await bench.boot_capture_after_warm_reset(dut, CFG, 2)


@cocotb.test()
@requires("REA-REQ-977")
async def test_boot_reload_after_a_long_warm_reset(dut):
    await bench.boot_capture_after_warm_reset(dut, CFG, 6)


@cocotb.test()
@requires("REA-REQ-977")
async def test_an_arm_on_the_first_edge_after_reset_installs_the_host_values(dut):
    await bench.arm_on_first_edge_after_reset(dut, CFG)


if __name__ == "__main__":
    main()
