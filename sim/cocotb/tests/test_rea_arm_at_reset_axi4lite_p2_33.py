# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P2.33 — a boot-time capture read back through rr_rea_axi4lite
(REA-REQ-977, REA-REQ-979).

The field case: a fault right after a flash boot, before Linux (or any host)
can write a register. The core is built with G_ARM_AT_RESET and the
G_RESET_* trigger, and its register door is the AXI4-Lite bridge
(G_REG_IFACE = "external"), so the host that reads the capture is the CPU
behind the PS AXI port, not a JTAG probe.

On such a board the AXI side is not alive while the PL boots: the PS holds
the AXI reset (FCLK_RESETn / the interconnect reset) until its boot loader
releases it, and the AXI clock may not run at all yet. The sample domain
runs on its own clock and power-on reset. So the boot event triggers, the
window freezes and the CRC sweep publishes while the register domain is in
reset or unclocked. These tests reproduce exactly that, then release the
AXI side and read with AXI READS ONLY:

- every register-bus write strobe is counted from time zero and must stay
  0 (reg_wr_en_probe_o, the harness observation point of REA-REQ-907);
- STATUS reads triggered | done | crc_valid | armed_at_reset;
- the window geometry and trigger registers read their G_RESET_* values;
- CAPTURE_EPOCH reads 1;
- the frozen window holds the boot transition (hard-coded expectation);
- CRC_SAMPLE equals zlib.crc32 of the whole buffer read through DATA_BASE
  over AXI: two independent readback paths and an independent algorithm.

The JTAG-door tests (test_rea_arm_at_reset_top_p2_32) never hold the
register-domain reset while the capture completes, and never read through
the AXI bridge.
"""

from __future__ import annotations

import struct
import sys as _sys
import zlib
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge, Timer

_tb = str(Path(__file__).resolve().parent)
if _tb not in _sys.path:
    _sys.path.insert(0, _tb)
del _tb

from engine.simulation import run_simulation  # noqa: E402
from sdk.cocotb_helpers import requires  # noqa: E402

SAMPLE_W = 12
DEPTH = 64
RESET_PRETRIG = 8
RESET_POSTTRIG = 10
RESET_CAPTURE_LEN = 19
RESET_TRIG_MODE = 0x01
RESET_TRIG_VALUE = 0x124
RESET_TRIG_MASK = 0xFFF

GENERICS = {
    "G_SAMPLE_W": SAMPLE_W,
    "G_DEPTH": DEPTH,
    "G_TIMESTAMP_W": 32,
    "G_NUM_CHAN": 1,
    "G_TRIG_CONDS": 4,
    "G_NUM_SOURCE": 1,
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

ADDR_VERSION = 0x00
ADDR_STATUS = 0x08
ADDR_PRETRIG = 0x14
ADDR_POSTTRIG = 0x18
ADDR_CAPTURE_LEN = 0x1C
ADDR_TRIG_MODE = 0x20
ADDR_TRIG_VALUE = 0x24
ADDR_TRIG_MASK = 0x28
ADDR_START_PTR = 0xC8
ADDR_CRC_SAMPLE = 0xE4
ADDR_CAPTURE_EPOCH = 0xEC
ADDR_PRETRIG_VALID = 0xF0
ADDR_DATA_BASE = 0x100

STATUS_TRIGGERED = 1 << 1
STATUS_DONE = 1 << 2
STATUS_CRC_VALID = 1 << 4
STATUS_ARMED_AT_RESET = 1 << 10

VERSION_V0_19 = 0x52454115

BOOT_SETTLE_CYCLES = 1000

ACLK_PERIOD_NS = 10.0
SAMPLE_PERIOD_NS = 8.0

# Hard-coded expected 19-sample boot window around RESET_TRIG_VALUE = 0x124:
# 8 pre-trigger samples (0x11C..0x123), the trigger cell 0x124, and 10
# post-trigger samples (0x125..0x12E).
EXPECTED_BOOT_WINDOW = [
    0x11C, 0x11D, 0x11E, 0x11F, 0x120, 0x121, 0x122, 0x123,
    0x124,
    0x125, 0x126, 0x127, 0x128, 0x129, 0x12A, 0x12B, 0x12C, 0x12D, 0x12E,
]

EXPECTED_STATUS = (
    STATUS_TRIGGERED | STATUS_DONE | STATUS_CRC_VALID | STATUS_ARMED_AT_RESET
)


def main() -> None:
    run_simulation(
        top_level="rr_rea_axi_harness",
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
                str(_RTL_DIR / "rr_rea_axi4lite.vhd"),
                str(_RTL_DIR / "rr_rea_axis_window.vhd"),
                str(_RTL_DIR / "rr_rea_top.vhd"),
                str(_FIX / "rr_rea_axi_harness.vhd"),
            ],
        },
        generics=GENERICS,
        waves=False,
        simulator="nvc",
    )


# ── AXI4-Lite master (reads only: this host never writes) ───────────


async def _axi_read(dut, addr: int) -> int:
    dut.araddr_i.value = addr
    dut.arvalid_i.value = 1
    for _ in range(64):
        await RisingEdge(dut.aclk_i)
        if dut.arready_o.value == 1:
            break
    else:
        raise AssertionError(f"arready never asserted for 0x{addr:03X}")
    dut.arvalid_i.value = 0
    for _ in range(64):
        await RisingEdge(dut.aclk_i)
        if dut.rvalid_o.value == 1 and dut.rready_i.value == 1:
            break
    else:
        raise AssertionError(f"rvalid never asserted for 0x{addr:03X}")
    assert int(dut.rresp_o.value) == 0, "read response must be OKAY"
    return int(dut.rdata_o.value)


async def _count_writes(dut, box: list[int]) -> None:
    """Count every register-bus write strobe, from time zero (REA-REQ-907
    observation point). The boot capture must need none."""
    while True:
        await RisingEdge(dut.aclk_i)
        await ReadOnly()
        if dut.reg_wr_en_probe_o.value == 1:
            box[0] += 1


def _init_inputs(dut) -> None:
    dut.aclk_i.value = 0
    dut.aresetn_i.value = 0
    dut.awvalid_i.value = 0
    dut.awaddr_i.value = 0
    dut.wvalid_i.value = 0
    dut.wdata_i.value = 0
    dut.wstrb_i.value = 0xF
    dut.arvalid_i.value = 0
    dut.araddr_i.value = 0
    dut.bready_i.value = 1
    dut.rready_i.value = 1
    # The TAP is not instantiated under G_REG_IFACE = "external": tie it off.
    dut.arst_i.value = 0
    dut.tck_i.value = 0
    dut.tdi_i.value = 0
    dut.capture_i.value = 0
    dut.shift_en_i.value = 0
    dut.update_i.value = 0
    dut.sel_i.value = 0
    dut.sample_rst_i.value = 1
    dut.probe_i.value = 0x100


async def _boot_sample_domain(dut) -> int:
    """sample_rst_i pulse, then the boot sequence 0x100..0x13F (it holds
    RESET_TRIG_VALUE), then filler long enough for the capture, the CRC
    sweep and its publication. Returns the trigger_pulse_o count."""
    await ClockCycles(dut.sample_clk_i, 6)
    dut.sample_rst_i.value = 0
    pulses = 0
    for step in range(64):
        await FallingEdge(dut.sample_clk_i)
        dut.probe_i.value = 0x100 + step
        await RisingEdge(dut.sample_clk_i)
        await ReadOnly()
        if int(dut.trigger_pulse_o.value) == 1:
            pulses += 1
    await FallingEdge(dut.sample_clk_i)
    dut.probe_i.value = 0xAAA
    # The two plane sweeps take ~432 sample cycles at G_DEPTH 64 (measured:
    # sweep_busy falls at filler cycle 432), then an 8-cycle publication
    # settle. 1000 cycles: the boot is long over before the PS lets go.
    await ClockCycles(dut.sample_clk_i, BOOT_SETTLE_CYCLES)
    await FallingEdge(dut.sample_clk_i)
    return pulses


async def _release_axi(dut) -> None:
    """The PS boot loader releases the AXI reset a few clocks later."""
    await ClockCycles(dut.aclk_i, 8)
    await FallingEdge(dut.aclk_i)
    dut.aresetn_i.value = 1
    await ClockCycles(dut.aclk_i, 8)


async def _read_and_check_boot_capture(dut, writes: list[int]) -> None:
    version = await _axi_read(dut, ADDR_VERSION)
    assert version == VERSION_V0_19, (
        f"VERSION over AXI4-Lite = 0x{version:08X}, want 0x{VERSION_V0_19:08X}"
    )

    status = await _axi_read(dut, ADDR_STATUS)
    assert status == EXPECTED_STATUS, (
        f"REA-REQ-979: STATUS over AXI4-Lite = 0x{status:08X}, want "
        f"0x{EXPECTED_STATUS:08X} (triggered|done|crc_valid|armed_at_reset). "
        "The boot capture completed while the register domain was in reset "
        "or unclocked; its STATUS did not survive the AXI reset release."
    )

    regs = {
        "PRETRIG": (ADDR_PRETRIG, RESET_PRETRIG),
        "POSTTRIG": (ADDR_POSTTRIG, RESET_POSTTRIG),
        "CAPTURE_LEN": (ADDR_CAPTURE_LEN, RESET_CAPTURE_LEN),
        "TRIG_MODE": (ADDR_TRIG_MODE, RESET_TRIG_MODE),
        "TRIG_VALUE": (ADDR_TRIG_VALUE, RESET_TRIG_VALUE),
        "TRIG_MASK": (ADDR_TRIG_MASK, RESET_TRIG_MASK),
        "PRETRIG_VALID": (ADDR_PRETRIG_VALID, RESET_PRETRIG),
        "CAPTURE_EPOCH": (ADDR_CAPTURE_EPOCH, 1),
    }
    for name, (addr, want) in regs.items():
        got = await _axi_read(dut, addr)
        assert got == want, (
            f"REA-REQ-979: {name} over AXI4-Lite = 0x{got:08X}, want "
            f"0x{want:08X}"
        )

    start = await _axi_read(dut, ADDR_START_PTR) & (DEPTH - 1)
    window = []
    for idx in range(RESET_CAPTURE_LEN):
        addr = ADDR_DATA_BASE + 4 * ((start + idx) % DEPTH)
        window.append(await _axi_read(dut, addr) & ((1 << SAMPLE_W) - 1))
    assert window == EXPECTED_BOOT_WINDOW, (
        f"REA-REQ-979: boot window over AXI4-Lite "
        f"{[hex(v) for v in window]} != {[hex(v) for v in EXPECTED_BOOT_WINDOW]}"
    )

    # Readback integrity: the on-chip sweep CRC against zlib over the whole
    # physical buffer, read in address order through DATA_BASE (REA-REQ-802).
    crc_on_chip = await _axi_read(dut, ADDR_CRC_SAMPLE)
    pages = b""
    for i in range(DEPTH):
        cell = await _axi_read(dut, ADDR_DATA_BASE + 4 * i)
        pages += struct.pack("<I", cell & ((1 << SAMPLE_W) - 1))
    crc_ref = zlib.crc32(pages) & 0xFFFFFFFF
    assert crc_on_chip == crc_ref, (
        f"REA-REQ-979: CRC_SAMPLE over AXI4-Lite 0x{crc_on_chip:08X} != zlib "
        f"CRC of the DATA_BASE readback 0x{crc_ref:08X}"
    )

    await ClockCycles(dut.aclk_i, 2)
    assert writes[0] == 0, (
        f"REA-REQ-979: {writes[0]} register-bus write strobe(s) seen: the boot "
        "capture must be readable with AXI reads only"
    )


@cocotb.test()
@requires("REA-REQ-977", "REA-REQ-979")
async def test_rea_req_979_boot_capture_while_axi_held_in_reset(dut):
    """The AXI clock runs but the PS holds aresetn low for the whole boot:
    the capture triggers, freezes and publishes its CRC with the register
    domain in reset. After the release, AXI reads alone return it."""
    _init_inputs(dut)
    writes = [0]
    cocotb.start_soon(Clock(dut.aclk_i, ACLK_PERIOD_NS, unit="ns").start())
    cocotb.start_soon(Clock(dut.sample_clk_i, SAMPLE_PERIOD_NS, unit="ns").start())
    cocotb.start_soon(_count_writes(dut, writes))

    pulses = await _boot_sample_domain(dut)
    assert pulses == 1, (
        f"REA-REQ-977: expected exactly 1 boot trigger_pulse_o with the AXI "
        f"side in reset, saw {pulses}"
    )
    await _release_axi(dut)
    await _read_and_check_boot_capture(dut, writes)


@cocotb.test()
@requires("REA-REQ-977", "REA-REQ-979")
async def test_rea_req_979_boot_capture_before_axi_clock_starts(dut):
    """The AXI clock is not running at all during the boot (the PS has not
    enabled it yet) and aresetn is low. The clock starts later, the reset
    releases, and AXI reads alone return the boot capture."""
    _init_inputs(dut)
    writes = [0]
    cocotb.start_soon(Clock(dut.sample_clk_i, SAMPLE_PERIOD_NS, unit="ns").start())

    pulses = await _boot_sample_domain(dut)
    assert pulses == 1, (
        f"REA-REQ-977: expected exactly 1 boot trigger_pulse_o with the AXI "
        f"clock stopped, saw {pulses}"
    )
    await Timer(3, unit="ns")
    cocotb.start_soon(Clock(dut.aclk_i, ACLK_PERIOD_NS, unit="ns").start())
    cocotb.start_soon(_count_writes(dut, writes))
    await _release_axi(dut)
    await _read_and_check_boot_capture(dut, writes)


if __name__ == "__main__":
    main()
