# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P2.33 / REA-REQ-980 — a reset-armed core with an unconfigured trigger
fails elaboration.

G_ARM_AT_RESET arms the core with no host involved, so its trigger can only
come from the G_RESET_* generics. Their defaults are all 0: TRIG_MODE op EQ
on an empty mask, which matches every sample. A build that sets only
G_ARM_AT_RESET => true therefore triggers on the first sample after
sample_rst_i and freezes a window that holds nothing but the reset itself.
The ticket names this a prohibited false fix ("a default that arms an
unconfigured trigger"), so such a build is refused. The refusal is a static
range violation (the RTL-P2.895 pattern) so no vendor tool can downgrade it
to a warning. The legal neighbours must still elaborate: a guard that also
rejects legal builds is a lockout, not a guard.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from sdk.cocotb_helpers import requires

_RTL = Path(__file__).resolve().parents[3] / "rtl"
_FIX = Path(__file__).resolve().parent / "fixtures"
_SOURCES = [
    _RTL / "rr_rea_pkg.vhd",
    _FIX / "rr_rea_build_id_stub.vhd",
    _RTL / "rr_rea_dpram.vhd",
    _RTL / "rr_rea_capture_fsm.vhd",
    _RTL / "rr_rea_regbank.vhd",
    _RTL / "rr_rea_cdc.vhd",
    _RTL / "rr_rea_pulse_xfer.vhd",
    _RTL / "rr_rea_jtag_iface.vhd",
    _RTL / "rr_rea_crc_sweep.vhd",
    _RTL / "rr_rea_fill_fsm.vhd",
    _RTL / "rr_rea_trust_core.vhd",
    _RTL / "rr_rea_axis_window.vhd",
    _RTL / "rr_rea_top.vhd",
]

GUARD = "C_RESET_TRIG_GUARD"

# TRIG_MODE fields (SPEC register map): [2] array_en, [3] ext_en,
# [7:4] op, [8] ext_and.
ARRAY_EN = 1 << 2
EXT_EN = 1 << 3
EXT_AND = 1 << 8
OP_NE = 1 << 4
OP_RISE = 4 << 4

# COND_CFG slot 0: [27:24] op, [23:16] field width, [15:8] field lsb.
COND_EQ_8BIT = (0 << 24) | (8 << 16) | (0 << 8)
COND_EQ_0BIT_LSB4 = (0 << 24) | (0 << 16) | (4 << 8)


def _elaborate(generics: dict) -> subprocess.CompletedProcess:
    # nvc when present, else ghdl --synth (REA-T3.4): the same fallback as
    # test_rea_qual_elab_guard_p2_7._elaborate, so a host without nvc runs
    # these checks instead of skipping them, and one with neither fails.
    nvc = shutil.which("nvc")
    with tempfile.TemporaryDirectory() as tmp:
        if nvc is not None:
            work = f"--work={tmp}/work"
            analyze = subprocess.run(
                [nvc, work, "--std=2008", "-a", *map(str, _SOURCES)],
                capture_output=True, text=True, errors="replace")
            assert analyze.returncode == 0, f"analyze failed: {analyze.stderr}"
            return subprocess.run(
                [nvc, work, "--std=2008", "-e", "rr_rea_top",
                 *[f"-g{k}={v}" for k, v in generics.items()]],
                capture_output=True, text=True, errors="replace")
        ghdl = shutil.which("ghdl")
        assert ghdl is not None, (
            "neither nvc nor ghdl is on PATH — REA elaboration guards cannot run"
        )
        return subprocess.run(
            [ghdl, "--synth", "--out=none", "-fcaret-diagnostics",
             "--std=08", f"--workdir={tmp}",
             *[f"-g{k}={v}" for k, v in generics.items()],
             *map(str, _SOURCES), "-e", "rr_rea_top"],
            capture_output=True, text=True, errors="replace")


_BASE = {"G_SAMPLE_W": 12, "G_DEPTH": 64, "G_TRIG_CONDS": 2}
_ARMED = {**_BASE, "G_ARM_AT_RESET": "true",
          "G_RESET_PRETRIG": 4, "G_RESET_POSTTRIG": 4}


@requires("REA-REQ-980")
@pytest.mark.parametrize("generics", [
    # Only G_ARM_AT_RESET set: every G_RESET_* trigger generic at its default.
    pytest.param({**_BASE, "G_ARM_AT_RESET": "true"}, id="defaults"),
    # A window, but still EQ on an empty mask.
    pytest.param({**_ARMED, "G_RESET_TRIG_MODE": 1,
                  "G_RESET_TRIG_VALUE": 0x124}, id="eq-mask-0"),
    # The mask's only bit lies above G_SAMPLE_W: empty inside the probe.
    pytest.param({**_ARMED, "G_RESET_TRIG_MODE": 1,
                  "G_RESET_TRIG_MASK": 0x1000}, id="mask-above-sample-w"),
    # External pin ORed in: the pattern still fires on every sample.
    pytest.param({**_ARMED, "G_RESET_TRIG_MODE": 1 | EXT_EN},
                 id="eq-mask-0-ext-or"),
    # Comparator array: slot 0 valid, EQ, 0-bit field.
    pytest.param({**_ARMED, "G_RESET_TRIG_MODE": ARRAY_EN,
                  "G_RESET_COND_CFG": COND_EQ_0BIT_LSB4},
                 id="array-eq-0bit"),
])
def test_rea_req_980_unconfigured_reset_trigger_fails_elaboration(generics):
    result = _elaborate(generics)
    out = result.stdout + result.stderr
    assert result.returncode != 0, (
        f"{generics} elaborated cleanly: a reset-armed core whose trigger "
        f"fires on every sample was accepted (REA-REQ-980):\n{out}")
    assert GUARD in out, (
        f"{generics} failed, but not through {GUARD}; another error may be "
        f"masking the guard:\n{out}")


@requires("REA-REQ-980")
@pytest.mark.parametrize("generics", [
    pytest.param(_BASE, id="arm-at-reset-off"),
    # G_ARM_AT_RESET = false ignores every G_RESET_*: no arm, nothing refused.
    pytest.param({**_BASE, "G_ARM_AT_RESET": "false",
                  "G_RESET_TRIG_MODE": 1}, id="off-eq-mask-0"),
    pytest.param({**_ARMED, "G_RESET_TRIG_MODE": 1,
                  "G_RESET_TRIG_VALUE": 0x124, "G_RESET_TRIG_MASK": 0xFFF},
                 id="eq-full-mask"),
    pytest.param({**_ARMED, "G_RESET_TRIG_MODE": 1 | OP_NE},
                 id="ne-mask-0"),
    pytest.param({**_ARMED, "G_RESET_TRIG_MODE": 1 | OP_RISE,
                  "G_RESET_TRIG_MASK": 0x001}, id="rise-bit0"),
    # The external pin ANDed in decides the trigger on its own.
    pytest.param({**_ARMED, "G_RESET_TRIG_MODE": 1 | EXT_EN | EXT_AND},
                 id="eq-mask-0-ext-and"),
    pytest.param({**_ARMED, "G_RESET_TRIG_MODE": ARRAY_EN,
                  "G_RESET_COND_CFG": COND_EQ_8BIT, "G_RESET_COND_VAL": 0x24},
                 id="array-eq-8bit"),
    # Array mode with no valid slot never fires on its own (cross-core
    # trigger_i still can): waiting is not a wrong capture.
    pytest.param({**_ARMED, "G_RESET_TRIG_MODE": ARRAY_EN},
                 id="array-no-slot"),
])
def test_rea_req_980_configured_reset_trigger_still_elaborates(generics):
    result = _elaborate(generics)
    assert result.returncode == 0, (
        f"{generics} was refused: the REA-REQ-980 guard rejects a legal "
        f"build:\n{result.stdout}{result.stderr}")
