# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
#
# rr_rea_jtag_microchip — Microchip PolarFire UJTAG wrapper (RTL-P3.1706).
#
# Moved from routertl (src/units + sim/cocotb/tests/units) into the package
# under REA-P2.13, so a consumer that installs routertl/rea gets the PolarFire
# wrapper too. The UJTAG hard macro is replaced in sim by
# fixtures/ujtag_bfm.vhd, a behavioural TAP model; the on-silicon witness is
# routertl examples/polarfire_soc_rea_demo (RTL-P2.1279).
#
# REA-P3.20: the TAP pins are driven by RouteRTL's JtagTapMaster
# (rr_cocotb_tb.drivers.jtag, routertl RTL-P3.2421, routertl >= 5.6.0), not
# by a hand-rolled tck_cycle / tap_reset / ir_scan / dr_scan. The master walks
# IEEE 1149.1 Figure 6-1 and attaches a strict JtagTapMonitor, so the UJTAG
# model is now checked too: Capture-IR must load 01 and TDO may only change
# while TCK is low. The hand-rolled helper checked neither.
#
# Mutant seam (REA-P3.20 done-when 2): REA_JTAG_TAP_MASTER_SRC names a Python
# file, relative to this directory, whose JtagTapMaster replaces the real one.
# mutants/jtag_tap_master_drop_dr_tck.py drops one Shift-DR TCK from every DR
# scan; both tests must go RED under it. Unset (always, outside a test-power
# run), the real JtagTapMaster is used.

import importlib.util as _ilu
import os as _os
import sys as _sys
from pathlib import Path as _Path

_tb = str(_Path(__file__).resolve().parent)
if _tb not in _sys.path:
    _sys.path.insert(0, _tb)
del _tb

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ClockCycles  # noqa: E402

from engine.simulation import run_simulation  # noqa: E402
from rr_cocotb_tb.drivers.jtag import JtagBus, JtagTapMaster  # noqa: E402

_HERE = _Path(__file__).resolve().parent
_RTL_DIR = _Path(__file__).resolve().parents[3] / "rtl"
_FIX = _HERE / "fixtures"

GENERICS = {
    "G_SAMPLE_W": 12,
    "G_DEPTH": 64,
    "G_TIMESTAMP_W": 32,
    "G_NUM_CHAN": 1,
    "G_NUM_SOURCE": 1,
    "G_CTRL_CHAIN": 1,
}

OPCODE_USER1 = 0x55
OPCODE_USER2 = 0x56
IR_W = 8    # UJTAG instruction register
DR_W = 49   # rr_rea_jtag_iface frame: write bit, 16-bit address, 32-bit data

# The hand-rolled helper ran TCK at 20 ns (10 ns low, 10 ns high).
TCK_PERIOD_NS = 20

ADDR_SAMPLE_W = 0x000C
ADDR_DEPTH = 0x0010
ADDR_SOURCE = 0x003C
ADDR_TIMESTAMP_W = 0x00C4


def _tap_master_class():
    """The JtagTapMaster to drive the pins with (see the mutant seam above)."""
    src = _os.environ.get("REA_JTAG_TAP_MASTER_SRC", "")
    if not src:
        return JtagTapMaster
    path = _Path(src)
    if not path.is_absolute():
        path = _HERE / path
    if not path.is_file():
        raise FileNotFoundError(f"REA_JTAG_TAP_MASTER_SRC={src}: no such file {path}")
    spec = _ilu.spec_from_file_location("_rea_tap_master_override", path)
    module = _ilu.module_from_spec(spec)
    spec.loader.exec_module(module)
    cocotb.log.warning("REA_JTAG_TAP_MASTER_SRC: driving the TAP with %s", path)
    return module.JtagTapMaster


def make_tap(dut) -> JtagTapMaster:
    """A free-running-TCK TAP master on jtag_tck_i/tms_i/tdi_i/tdo_o/trstb_i.

    One per cocotb test: its TCK clock and monitor end with the test.
    test_rea_wrapper_generics_microchip_p3_6 uses it too."""
    return _tap_master_class()(
        JtagBus.from_prefix(dut, "jtag"), log=dut._log, period_ns=TCK_PERIOD_NS)


async def tap_reset(tap: JtagTapMaster):
    """Reset the TAP through TRSTB (5 TCK), then go to Run-Test/Idle."""
    await tap.trst_reset(cycles=5)


async def ir_scan(tap: JtagTapMaster, opcode: int):
    """Load the UJTAG instruction register, end in Run-Test/Idle."""
    await tap.shift_ir(opcode, IR_W)


async def write_reg(tap: JtagTapMaster, addr: int, data: int):
    """Write 32-bit register over one 49-bit DR frame, then 5 RTI cycles."""
    frame = (1 << 48) | ((addr & 0xFFFF) << 32) | (data & 0xFFFFFFFF)
    await tap.shift_dr(frame, DR_W)
    await tap.idle(5)


async def read_reg(tap: JtagTapMaster, addr: int) -> int:
    """Read 32-bit register over two 49-bit DR scans, 16 RTI cycles between."""
    read_cmd = ((addr & 0xFFFF) << 32)
    await tap.shift_dr(read_cmd, DR_W)
    await tap.idle(16)
    readback = await tap.shift_dr(0, DR_W)
    return readback & 0xFFFFFFFF


@cocotb.test()
async def test_microchip_ujtag_tap_reset_and_read_geometry(dut):
    """Verify UJTAG TAP reset and register readback for SAMPLE_W, DEPTH, and TIMESTAMP_W."""
    cocotb.start_soon(Clock(dut.sample_clk_i, 10, unit="ns").start())
    dut.sample_rst_i.value = 1
    dut.probe_i.value = 0
    dut.ext_trigger_i.value = 0
    await ClockCycles(dut.sample_clk_i, 10)
    dut.sample_rst_i.value = 0
    await ClockCycles(dut.sample_clk_i, 5)

    tap = make_tap(dut)
    await tap_reset(tap)
    dut._log.info("TAP reset completed.")

    # Select UJTAG user opcode 0x55 (chain 1)
    await ir_scan(tap, OPCODE_USER1)
    dut._log.info(f"Loaded IR opcode 0x{OPCODE_USER1:02X}.")

    # Read SAMPLE_W (0x0C)
    sample_w = await read_reg(tap, ADDR_SAMPLE_W)
    dut._log.info(f"Read SAMPLE_W = {sample_w} (expected {GENERICS['G_SAMPLE_W']})")
    assert sample_w == GENERICS["G_SAMPLE_W"], f"SAMPLE_W mismatch: got {sample_w}, expected {GENERICS['G_SAMPLE_W']}"

    # Read DEPTH (0x10)
    depth = await read_reg(tap, ADDR_DEPTH)
    dut._log.info(f"Read DEPTH = {depth} (expected {GENERICS['G_DEPTH']})")
    assert depth == GENERICS["G_DEPTH"], f"DEPTH mismatch: got {depth}, expected {GENERICS['G_DEPTH']}"

    # Read TIMESTAMP_W (0xC4)
    ts_w = await read_reg(tap, ADDR_TIMESTAMP_W)
    dut._log.info(f"Read TIMESTAMP_W = {ts_w} (expected {GENERICS['G_TIMESTAMP_W']})")
    assert ts_w == GENERICS["G_TIMESTAMP_W"], f"TIMESTAMP_W mismatch: got {ts_w}, expected {GENERICS['G_TIMESTAMP_W']}"


@cocotb.test()
async def test_microchip_ujtag_source_write_and_isolation(dut):
    """Verify write-side SOURCE register driving source_o pins and opcode isolation."""
    cocotb.start_soon(Clock(dut.sample_clk_i, 10, unit="ns").start())
    dut.sample_rst_i.value = 0
    dut.probe_i.value = 0
    dut.ext_trigger_i.value = 0

    tap = make_tap(dut)
    await tap_reset(tap)
    await ir_scan(tap, OPCODE_USER1)

    # Initially source_o should be 0
    await ClockCycles(dut.sample_clk_i, 5)
    assert int(dut.source_o.value) == 0, "source_o not initially 0"

    # Write 1 to SOURCE register (0x3C)
    await write_reg(tap, ADDR_SOURCE, 1)
    await ClockCycles(dut.sample_clk_i, 10)
    dut._log.info(f"Written 1 to SOURCE, dut.source_o.value = {int(dut.source_o.value)}")
    assert int(dut.source_o.value) == 1, f"source_o expected 1, got {int(dut.source_o.value)}"

    # Write 0 to SOURCE register
    await write_reg(tap, ADDR_SOURCE, 0)
    await ClockCycles(dut.sample_clk_i, 10)
    dut._log.info(f"Written 0 to SOURCE, dut.source_o.value = {int(dut.source_o.value)}")
    assert int(dut.source_o.value) == 0, f"source_o expected 0, got {int(dut.source_o.value)}"

    # Isolation check: switch to OPCODE_USER2 (0x56) — core configured for chain 1 (0x55)
    await ir_scan(tap, OPCODE_USER2)
    dut._log.info(f"Loaded non-matching opcode 0x{OPCODE_USER2:02X} — testing isolation.")

    # Attempt to write 1 while unselected
    await write_reg(tap, ADDR_SOURCE, 1)
    await ClockCycles(dut.sample_clk_i, 10)
    dut._log.info(f"Unselected write attempt, dut.source_o.value = {int(dut.source_o.value)}")
    assert int(dut.source_o.value) == 0, "source_o modified while core was unselected (isolation failed!)"

    # Re-select with OPCODE_USER1
    await ir_scan(tap, OPCODE_USER1)
    await write_reg(tap, ADDR_SOURCE, 1)
    await ClockCycles(dut.sample_clk_i, 10)
    assert int(dut.source_o.value) == 1, "source_o failed to update after re-selecting matching opcode"


def main():
    """Run simulation for rr_rea_microchip"""
    rtl = [
        "rr_rea_pkg.vhd", "rr_rea_fill_fsm.vhd", "rr_rea_cdc.vhd", "rr_rea_pulse_xfer.vhd",
        "rr_rea_dpram.vhd", "rr_rea_crc_sweep.vhd", "rr_rea_trust_core.vhd",
        "rr_rea_trig_xbar.vhd", "rr_rea_capture_fsm.vhd",
        "rr_rea_regbank.vhd", "rr_rea_jtag_iface.vhd",
        "rr_rea_axis_window.vhd", "rr_rea_top.vhd",
    ]
    sources = [str(_FIX / "rr_rea_build_id_stub.vhd")]
    sources += [str(_RTL_DIR / f) for f in rtl]
    sources += [
        str(_FIX / "ujtag_bfm.vhd"),
        str(_RTL_DIR / "rr_rea_jtag_microchip.vhd"),
    ]
    run_simulation(
        top_level="rr_rea_microchip",
        module="test_rea_jtag_microchip",
        custom_libraries={"work": sources},
        generics=GENERICS,
        waves=True,
    )


if __name__ == "__main__":
    main()
