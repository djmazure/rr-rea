# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-T3.4 — REA elaboration guards run unskipped without nvc via GHDL.

`sim/cocotb/tests/test_rea_qual_elab_guard_p2_7.py`, its consumer
`sim/cocotb/tests/test_rea_seq_elab_guard_p3_7.py`, and
`sim/cocotb/tests/test_rea_arm_at_reset_unconfigured_guard_p2_33.py` (which
keeps its own copy of the elaboration helper) previously
skipped all 24 elaboration checks whenever `nvc` was absent from PATH
(`needs_nvc`), even on hosts that provide `ghdl` (which `tests/` requires
unconditionally), and exited 0 (`skipped`) when neither elaborator was on PATH.
In addition, Ubuntu's GHDL 1.0 `--synth` crashed on `rr_rea_top` at two
synthesis-time `unsigned /= 0` expressions (`rea_reset_pf_thr_m1` in
`rr_rea_pkg.vhd` and `C_RESET_EXACT_COUNT` in `rr_rea_capture_fsm.vhd`) that a
bench with a newer `ghdl` earlier in PATH silently shadowed.

These tests verify four independent invariants:
1. With `nvc` removed from PATH, all 24 elaboration checks (8 illegal
   static-range refusals + 16 legal neighbours across the three guard files)
   execute and pass with 0 skips, once per distinct `ghdl` installed on the
   host, each placed first on PATH. A bench whose first `ghdl` is a newer
   build would otherwise never exercise Ubuntu's `/usr/bin/ghdl` 1.0, the
   build a landing reviewer saw fail every legal configuration.
2. With both `nvc` and `ghdl` removed from PATH, all 24 checks fail closed,
   each on the assertion naming the missing elaborators, with 0 skips.
3. Default-arm (`G_ARM_AT_RESET=false`) `ghdl --synth` of `rr_rea_top` succeeds
   under every `ghdl` executable installed on the host PATH (covering
   `rea_reset_pf_thr_m1` under Ubuntu's `/usr/bin/ghdl` 1.0 even when shadowed).
4. Decimated reset-arm (`G_ARM_AT_RESET=true`, `G_RESET_DECIM=1`) `ghdl --synth`
   of `rr_rea_top` succeeds under every `ghdl` executable installed on the host
   PATH (covering `C_RESET_EXACT_COUNT` under Ubuntu's `/usr/bin/ghdl` 1.0).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
QUAL_GUARD = REPO / "sim" / "cocotb" / "tests" / "test_rea_qual_elab_guard_p2_7.py"
SEQ_GUARD = REPO / "sim" / "cocotb" / "tests" / "test_rea_seq_elab_guard_p3_7.py"
RESET_TRIG_GUARD = (
    REPO / "sim" / "cocotb" / "tests" / "test_rea_arm_at_reset_unconfigured_guard_p2_33.py"
)

_RTL = REPO / "rtl"
_FIX = REPO / "sim" / "cocotb" / "tests" / "fixtures"
_TOP_SOURCES = (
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
)

_SAFE_ENV_KEYS = (
    "HOME",
    "TMPDIR",
    "PYTHONPATH",
    "PYTHONUSERBASE",
    "LD_LIBRARY_PATH",
    "LANG",
    "LC_ALL",
)


def _path_without(
    dest: Path, excluded: set[str], ghdl: Path | None = None
) -> str:
    """Build a single-directory PATH symlinking host executables minus `excluded`.

    With `ghdl` given, `dest/ghdl` is a wrapper that execs that exact binary
    (an exec keeps argv[0] absolute, so Ubuntu's `/usr/bin/ghdl` shell wrapper
    still finds its `ghdl-mcode` backend beside it), and every other `ghdl*`
    executable on the host PATH is left out.
    """
    dest.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    if ghdl is not None:
        wrapper = dest / "ghdl"
        wrapper.write_text(f'#!/bin/sh\nexec "{ghdl}" "$@"\n')
        wrapper.chmod(0o755)
        seen.add("ghdl")
        excluded = excluded | {"ghdl"}
    for raw_dir in os.environ.get("PATH", "").split(os.pathsep):
        if not raw_dir:
            continue
        dir_path = Path(raw_dir)
        if not dir_path.is_dir():
            continue
        for entry in dir_path.iterdir():
            name = entry.name
            if name in excluded or name in seen:
                continue
            if ghdl is not None and name.startswith("ghdl"):
                continue
            if os.access(entry, os.X_OK) and not entry.is_dir():
                (dest / name).symlink_to(entry)
                seen.add(name)
    return str(dest)


def _all_host_ghdls() -> list[Path]:
    """Return every distinct `ghdl` executable across PATH (plus /usr/bin/ghdl)."""
    found: list[Path] = []
    seen_real: set[Path] = set()
    candidates = [
        Path(raw_dir) / "ghdl"
        for raw_dir in os.environ.get("PATH", "").split(os.pathsep)
        if raw_dir
    ]
    candidates.append(Path("/usr/bin/ghdl"))
    for cand in candidates:
        if not cand.exists() or cand.is_dir() or not os.access(cand, os.X_OK):
            continue
        real = cand.resolve()
        if real in seen_real:
            continue
        seen_real.add(real)
        found.append(cand)
    return found


def _clean_env(path_value: str, tmp_dir: Path) -> dict[str, str]:
    env: dict[str, str] = {
        "PATH": path_value,
        "TMPDIR": str(tmp_dir),
        "PYTHONDONTWRITEBYTECODE": "1",
        "RR_NO_PYTHON_DEPRECATION_WARNING": "1",
    }
    for key in _SAFE_ENV_KEYS:
        val = os.environ.get(key)
        if val is not None and key not in env:
            env[key] = val
    return env


def _run_elab_guards(path_value: str, tmp_dir: Path) -> subprocess.CompletedProcess[str]:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-v",
            "-p",
            "no:cacheprovider",
            str(QUAL_GUARD),
            str(SEQ_GUARD),
            str(RESET_TRIG_GUARD),
        ],
        cwd=REPO,
        env=_clean_env(path_value, tmp_dir),
        capture_output=True,
        text=True,
        errors="replace",
        timeout=240,
    )


def _synth_top_with_ghdl(
    ghdl: Path, workdir: Path, generics: dict[str, int | str]
) -> subprocess.CompletedProcess[str]:
    workdir.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [
            str(ghdl),
            "--synth",
            "--out=none",
            "-fcaret-diagnostics",
            "--std=08",
            f"--workdir={workdir}",
            *[f"-g{k}={v}" for k, v in generics.items()],
            *map(str, _TOP_SOURCES),
            "-e",
            "rr_rea_top",
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=120,
    )


_HOST_GHDLS = _all_host_ghdls()


@pytest.mark.parametrize(
    "ghdl",
    # An empty host list must fail, not collect as an empty (skipped) set.
    _HOST_GHDLS or [None],
    ids=[str(g) for g in _HOST_GHDLS] or ["no-ghdl-on-host"],
)
def test_elab_guards_pass_unskipped_without_nvc(
    tmp_path: Path, ghdl: Path | None
) -> None:
    assert ghdl is not None, (
        "ghdl must be installed on the host to verify the GHDL elaboration fallback"
    )
    no_nvc_path = _path_without(tmp_path / "no_nvc_bin", {"nvc"}, ghdl=ghdl)
    assert shutil.which("nvc", path=no_nvc_path) is None
    assert shutil.which("ghdl", path=no_nvc_path) == str(tmp_path / "no_nvc_bin" / "ghdl")
    proc = _run_elab_guards(no_nvc_path, tmp_path / "run_tmp")
    out = proc.stdout + proc.stderr
    assert (
        proc.returncode == 0
        and "24 passed" in out
        and "skipped" not in out.lower()
    ), (
        f"REA-T3.4: elab guards did not run 24 passed unskipped without nvc "
        f"under {ghdl}:\n{out}"
    )


def test_elab_guards_fail_closed_without_nvc_or_ghdl(tmp_path: Path) -> None:
    no_elab_path = _path_without(tmp_path / "no_elab_bin", {"nvc", "ghdl"})
    assert shutil.which("nvc", path=no_elab_path) is None
    assert shutil.which("ghdl", path=no_elab_path) is None
    proc = _run_elab_guards(no_elab_path, tmp_path / "run_tmp")
    out = proc.stdout + proc.stderr
    # One traceback line per check: each guard file carries its own
    # `_elaborate` fail-closed assert (test_rea_arm_at_reset_unconfigured_guard_p2_33
    # keeps a local copy), so every check must fail on that message.
    named = len(re.findall(
        r"^E\s+AssertionError: neither nvc nor ghdl is on PATH — REA elaboration "
        r"guards cannot run$", out, flags=re.M))
    assert (
        proc.returncode != 0
        and "24 failed" in out
        and "skipped" not in out.lower()
        and named == 24
    ), (
        f"REA-T3.4: elab guards did not fail closed without nvc or ghdl "
        f"({named} of 24 failures name the missing elaborators):\n{out}"
    )


def test_top_elaborates_under_every_host_ghdl_for_default_arm(tmp_path: Path) -> None:
    ghdls = _all_host_ghdls()
    assert ghdls, "ghdl must be installed on the host"
    failures: list[str] = []
    for idx, ghdl in enumerate(ghdls):
        res = _synth_top_with_ghdl(
            ghdl,
            tmp_path / f"default_arm_{idx}",
            {"G_SAMPLE_W": 12, "G_DEPTH": 16, "G_QUAL_CONDS": 0, "G_TIMESTAMP_W": 0},
        )
        if res.returncode != 0:
            failures.append(f"{ghdl} (rc={res.returncode}):\n{res.stdout}{res.stderr}")
    assert not failures, (
        "REA-T3.4: default-arm rr_rea_top failed GHDL --synth on host ghdl:\n"
        + "\n".join(failures)
    )


def test_top_elaborates_under_every_host_ghdl_for_decimated_reset_arm(
    tmp_path: Path,
) -> None:
    ghdls = _all_host_ghdls()
    assert ghdls, "ghdl must be installed on the host"
    failures: list[str] = []
    for idx, ghdl in enumerate(ghdls):
        res = _synth_top_with_ghdl(
            ghdl,
            tmp_path / f"reset_arm_{idx}",
            {
                "G_SAMPLE_W": 12,
                "G_DEPTH": 16,
                "G_ARM_AT_RESET": "true",
                "G_RESET_TRIG_MODE": 1,
                "G_RESET_TRIG_MASK": 1,
                "G_RESET_DECIM": 1,
            },
        )
        if res.returncode != 0:
            failures.append(f"{ghdl} (rc={res.returncode}):\n{res.stdout}{res.stderr}")
    assert not failures, (
        "REA-T3.4: decimated reset-arm rr_rea_top failed GHDL --synth on host ghdl:\n"
        + "\n".join(failures)
    )
