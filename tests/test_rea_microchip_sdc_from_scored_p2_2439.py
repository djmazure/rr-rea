# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""RTL-P2.2439 — the Libero CDC bounds keep the -from form SmartTime scores.

constraints/rr_rea_scoped_microchip.sdc bounds every crossing into a
synchronizer first stage with `set_max_delay 5.000` and waives its hold with
`set_min_delay -33.333`, both `-from [get_cells {*}]`. Synplify (Libero's
synthesis) rejects that -from list ("@E ... the from list is incorrect: it
contains no clock, primary input, sequential cell, or sequential cell clock
pin") and drops the two lines at synthesis only; synthesis still completes.
Two forms Synplify accepts look like the fix and are not:

Measured 2026-11-16, PolarFire SoC MPFS095T, Libero 2025.2, a design with the
REA under u_rea, each form with deliberately impossible bounds (max 0.05 ns,
min +30 ns) so a scored bound must report violations:

  -from [get_cells {*}]   SmartTime: 20 setup paths, worst -1.810 ns, and 20 hold
                          paths, worst -31.123 ns, all ending at u_cdc_*/s1:D (SCORED)
  -from [all_registers]   SmartTime: "Timing constraints have been met", no path (NOT SCORED)
  -to only (no -from)     SmartTime: "Timing constraints have been met", no path (NOT SCORED)

Replacing the -from with either Synplify-clean form would leave every REA
crossing unbounded at timing signoff without a single error. This test pins
the scored form on both lines.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SDC = REPO / "constraints" / "rr_rea_scoped_microchip.sdc"
TARGET = "[get_cells {*/u_top/*u_cdc_*/s1*}]"


def _commands(name: str) -> list[str]:
    lines = [ln.strip() for ln in SDC.read_text(encoding="utf-8").splitlines()]
    return [ln for ln in lines if ln.startswith(name + " ")]


def _from_list(cmd: str) -> str | None:
    m = re.search(r"-from\s+(\[[^\]]*\])", cmd)
    return m.group(1) if m else None


def test_both_cdc_bounds_exist_once_and_target_the_first_stages():
    for name in ("set_max_delay", "set_min_delay"):
        cmds = _commands(name)
        assert len(cmds) == 1, f"{name}: expected one command, found {cmds}"
        assert cmds[0].endswith("-to " + TARGET), cmds[0]


def test_both_cdc_bounds_use_the_from_list_smarttime_scores():
    for name in ("set_max_delay", "set_min_delay"):
        (cmd,) = _commands(name)
        assert _from_list(cmd) == "[get_cells {*}]", (
            f"{name} -from is {_from_list(cmd)!r}: only [get_cells {{*}}] is scored by "
            "SmartTime; [all_registers] and a missing -from pass Synplify but bound "
            "nothing at signoff (RTL-P2.2439)"
        )


def test_the_bound_values_are_unchanged():
    (mx,) = _commands("set_max_delay")
    (mn,) = _commands("set_min_delay")
    assert mx.split()[1] == "5.000" and mn.split()[1] == "-33.333"
