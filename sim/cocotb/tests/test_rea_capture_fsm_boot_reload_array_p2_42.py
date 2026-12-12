# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P2.42 — condition array: the G_ARM_AT_RESET boot comparator-array slot
value AND mask (cond_values_r / cond_masks_r) are back in the wide registers
before the first compare after a WARM sample_rst_i (rr_rea_capture_fsm
directly, TRIG_MODE bit 2, no storage qualifier).

Boot: slot 0 = EQ on bits [7:0] with value 0x24 (value 0x024 under mask
0x0FF). The host arms slot 0 = 0x03C under mask 0xFFF. The boot event 0x124
matches only the boot value under the boot mask: a stale host value or a stale
host mask loses it. See rea_boot_reload_bench.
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

# Comparator-array slot 0: op=EQ (0), width=8 bits, lsb=0, value=0x24.
RESET_COND_CFG = (0 << 24) | (8 << 16) | (0 << 8)

GENERICS = {
    "G_SAMPLE_W": 12,
    "G_DEPTH": bench.DEPTH,
    "G_TRIG_CONDS": 1,
    "G_QUAL_CONDS": 0,
    "G_ARM_AT_RESET": True,
    "G_RESET_PRETRIG": bench.BOOT_PRE,
    "G_RESET_POSTTRIG": bench.BOOT_POST,
    "G_RESET_TRIG_MODE": 1 << 2,     # C_TRIG_MODE_BIT_ARRAY_EN
    "G_RESET_COND_CFG": RESET_COND_CFG,
    "G_RESET_COND_VAL": 0x24,
}


def _program(dut) -> None:
    dut.trig_mode_i.value = 1 << 2
    dut.array_enable_i.value = 1
    dut.cond_values_i.value = 0x03C
    dut.cond_masks_i.value = 0xFFF
    dut.cond_ops_i.value = 0
    dut.cond_valid_i.value = 1


CFG = {
    "program": _program,
    "boot_event": 0x124,
    "host_event": 0x03C,
    "idle": 0x000,
    "after": lambda k: 0x100 + k,
    "expect_post": None,
    "accept_edge": 1,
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
