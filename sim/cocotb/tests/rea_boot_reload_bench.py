# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""Shared bench for the REA-P2.42 boot-reload tests on rr_rea_capture_fsm.

Every module drives the FSM directly with G_ARM_AT_RESET = True and a host
configuration that differs from the boot one in VALUE and in MASK, so a value
or a mask register left at the host setting changes the outcome:

- `boot_event` matches the boot trigger (value under the boot mask) and does
  not match the host trigger, nor the boot value under the host mask, nor the
  host value under the boot mask.
- The host geometry (PRETRIG 3, POSTTRIG 6) differs from the boot geometry
  (2, 4), and the frozen window's trigger offset is checked.
- The host arm is shown taken by the control state (armed_at_reset_o falls on
  the edge that takes it), not only by armed_o, which the boot reset sets too.

A module passes a dict:
  program(dut)        drive the host trigger / qualifier configuration inputs
  boot_event          sample that must trigger after the warm reset
  host_event          sample that must trigger after a host arm
  idle                sample between events (stored if a qualifier is on,
                      never a trigger)
  after(k)            samples following the boot event (k = 0, 1, ...)
  expect_post         the post-trigger cells after a boot capture, or None
  accept_edge         edges after the arm pulse at which the control takes it
                      (1 without a qualifier, 2 with one: the staged arm)
"""

from __future__ import annotations

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge

DEPTH = 64
BOOT_PRE = 2
BOOT_POST = 4
HOST_PRE = 3
HOST_POST = 6

INPUTS = (
    "probe_i", "arm_pulse_i", "reset_pulse_i", "trigger_i", "force_i",
    "pretrig_len_i", "posttrig_len_i", "trig_value_i", "trig_mask_i",
    "trig_mode_i", "decim_ratio_i", "seq_enable_i", "seq_values_i",
    "seq_masks_i", "seq_counts_i", "array_enable_i", "cond_values_i",
    "cond_masks_i", "cond_ops_i", "cond_valid_i", "ext_trigger_i",
    "ext_enable_i", "ext_and_i", "qual_enable_i", "qual_or_i",
    "qual_values_i", "qual_masks_i", "qual_ops_i", "qual_valid_i",
)


async def power_up(dut) -> None:
    for sig in INPUTS:
        getattr(dut, sig).value = 0
    dut.sample_rst_i.value = 1
    cocotb.start_soon(Clock(dut.sample_clk_i, 8.0, unit="ns").start())
    await ClockCycles(dut.sample_clk_i, 4)
    await FallingEdge(dut.sample_clk_i)
    dut.sample_rst_i.value = 0


async def record_write(dut, cells: dict[int, int]) -> None:
    """Record the DPRAM write the NEXT rising edge performs."""
    await ReadOnly()
    if int(dut.dpram_we_o.value) == 1:
        cells[int(dut.dpram_addr_o.value)] = int(dut.dpram_din_o.value)


async def _idle(dut, cfg, n: int) -> None:
    for _ in range(n):
        await FallingEdge(dut.sample_clk_i)
        dut.probe_i.value = cfg["idle"]


async def host_arm(dut, cfg) -> None:
    """Arm the host configuration and prove the control and the data took it."""
    await FallingEdge(dut.sample_clk_i)
    cfg["program"](dut)
    dut.pretrig_len_i.value = HOST_PRE
    dut.posttrig_len_i.value = HOST_POST
    dut.arm_pulse_i.value = 1
    await FallingEdge(dut.sample_clk_i)
    dut.arm_pulse_i.value = 0
    await _idle(dut, cfg, HOST_PRE + 8)          # past the host arm's hold-off
    await FallingEdge(dut.sample_clk_i)
    dut.probe_i.value = cfg["boot_event"]
    await _idle(dut, cfg, 4)
    await ReadOnly()
    assert int(dut.armed_o.value) == 1, "the host arm did not take"
    assert int(dut.armed_at_reset_o.value) == 0, (
        "armed_at_reset_o still 1 after the host arm: the control state did "
        "not take it")
    assert int(dut.triggered_o.value) == 0, (
        "the boot event triggered under the host configuration: the host "
        "values were not installed, so the test could not see a stale reload")


async def warm_reset(dut, edges: int) -> None:
    """sample_rst_i high for `edges` rising edges; returns at the falling edge
    where it is released (the caller drives the first post-reset sample)."""
    await FallingEdge(dut.sample_clk_i)
    dut.sample_rst_i.value = 1
    for _ in range(edges):
        await RisingEdge(dut.sample_clk_i)
        await FallingEdge(dut.sample_clk_i)
    dut.sample_rst_i.value = 0


async def boot_capture_after_warm_reset(dut, cfg, edges: int) -> None:
    await power_up(dut)
    await host_arm(dut, cfg)
    await warm_reset(dut, edges)
    dut.probe_i.value = cfg["boot_event"]        # the first sample after release
    cells: dict[int, int] = {}
    await record_write(dut, cells)
    for k in range(24):
        await FallingEdge(dut.sample_clk_i)
        dut.probe_i.value = cfg["after"](k)
        await record_write(dut, cells)
    await RisingEdge(dut.sample_clk_i)
    await ReadOnly()
    ev = cfg["boot_event"]
    assert int(dut.triggered_o.value) == 1, (
        f"REA-P2.42: after a {edges}-edge warm sample_rst_i the boot event "
        f"{ev:#05x} on the first sample did not trigger: a wide trigger "
        "register (value or mask) still held the host setting")
    assert int(dut.done_o.value) == 1
    assert int(dut.armed_at_reset_o.value) == 1
    trig, start = int(dut.trig_ptr_o.value), int(dut.start_ptr_o.value)
    assert cells.get(trig) == ev, (
        f"REA-P2.42: trigger cell {cells.get(trig)!r} at TRIG_PTR {trig}, want "
        f"{ev:#05x} (a stale qualifier drops the trigger sample; cells "
        f"{sorted(cells.items())})")
    assert (trig - start) % DEPTH == BOOT_PRE, (
        f"REA-P2.42: window offset {(trig - start) % DEPTH}, want the boot "
        f"PRETRIG {BOOT_PRE} (the host geometry {HOST_PRE} survived the reset)")
    if cfg["expect_post"] is not None:
        post = [cells.get((trig + 1 + i) % DEPTH) for i in range(BOOT_POST)]
        assert post == cfg["expect_post"], (
            f"REA-P2.42: post-trigger cells {post}, want {cfg['expect_post']} "
            "(a stale qualifier value or mask)")


async def arm_on_first_edge_after_reset(dut, cfg) -> None:
    """An arm on the first edge out of a warm reset is taken by the control
    state and the wide registers together (T2 rv-1939d91d7b H2)."""
    await power_up(dut)
    await host_arm(dut, cfg)
    await warm_reset(dut, 1)
    dut.arm_pulse_i.value = 1                    # arm on the first edge after release
    seen = []
    for k in range(3):
        await RisingEdge(dut.sample_clk_i)
        await ReadOnly()
        seen.append(int(dut.armed_at_reset_o.value))
        await FallingEdge(dut.sample_clk_i)
        dut.arm_pulse_i.value = 0
        dut.probe_i.value = cfg["idle"]
    acc = cfg["accept_edge"]
    assert seen[acc - 1] == 0 and all(v == 1 for v in seen[:acc - 1]), (
        f"REA-P2.42: armed_at_reset_o after the edges following the arm {seen}; "
        f"the control state must take the arm on edge {acc}")
    await _idle(dut, cfg, HOST_PRE + 8)
    await FallingEdge(dut.sample_clk_i)
    dut.probe_i.value = cfg["boot_event"]
    await _idle(dut, cfg, 4)
    await ReadOnly()
    assert int(dut.triggered_o.value) == 0, (
        "REA-P2.42: the boot event triggered after an arm on the first edge out "
        "of reset: the control took the host arm but a wide register kept the "
        "boot configuration (mixed configuration)")
    cells: dict[int, int] = {}
    await FallingEdge(dut.sample_clk_i)
    dut.probe_i.value = cfg["host_event"]
    await record_write(dut, cells)
    for _ in range(HOST_POST + 4):
        await FallingEdge(dut.sample_clk_i)
        dut.probe_i.value = cfg["idle"]
        await record_write(dut, cells)
    await RisingEdge(dut.sample_clk_i)
    await ReadOnly()
    he = cfg["host_event"]
    assert int(dut.triggered_o.value) == 1, (
        f"REA-P2.42: the host event {he:#05x} did not trigger after the host arm")
    trig, start = int(dut.trig_ptr_o.value), int(dut.start_ptr_o.value)
    assert cells.get(trig) == he, (
        f"REA-P2.42: trigger cell {cells.get(trig)!r}, want {he:#05x}: a wide "
        "register kept the boot configuration while the control took the host "
        f"arm (cells {sorted(cells.items())})")
    assert (trig - start) % DEPTH == HOST_PRE, (
        f"REA-P2.42: window offset {(trig - start) % DEPTH}, want the host "
        f"PRETRIG {HOST_PRE}: the control state did not take the host arm")
