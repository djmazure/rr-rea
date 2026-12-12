# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
#
# rr_rea — every technical-contract clock names a clock the constraints create
# (REA-P2.44).
#
# This is a PYTEST (not a cocotb test): it reads requirements.yml and the
# constraint files, no simulator. No cocotb import, so `rr sim` does not try
# to run it.
#
# Why: requirements.yml technical.clocks[].name is the clock name as the
# timing constraints name it; rr judges each fmax floor against the clock STA
# reports under that name. The floor named sample_clk_i while
# constraints/rea_fmax_ooc.xdc created `-name sample_clk` on port
# sample_clk_i, so every OOC impl (jobs 74f5a9ca7c55, e4458c31d848,
# 2026-12-12) routed and was then refused: "STA timed no clock named
# sample_clk_i (timed: sample_clk, tck_i)". No rea build had its fmax floor
# judged, and the SPEC "Resources and Fmax per configuration" table could not
# be re-measured through rr.

from __future__ import annotations

import re
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parents[3]
_REQUIREMENTS = _ROOT / "requirements.yml"
_CONSTRAINTS = _ROOT / "constraints"

# create_clock ... -name <n> ...   (n bare or in braces; a $variable is not
# statically resolvable and is skipped). Without -name, the tools name the clock
# after its source object: [get_ports X] / [get_pins X] -> X.
_CREATE = re.compile(r"^\s*create_clock\b(?P<args>[^\n]*)", re.MULTILINE)
_NAME = re.compile(r"-name\s+(?:\{(?P<braced>[^}]+)\}|(?P<bare>[^\s\]]+))")
_SOURCE = re.compile(r"\[\s*get_(?:ports|pins)\s+(?:\{(?P<braced>[^}]+)\}|(?P<bare>[^\s\]]+))")


def constraint_clock_names(text: str) -> set[str]:
    """The clock names a constraint file's create_clock commands create."""
    names: set[str] = set()
    for create in _CREATE.finditer(text):
        args = create.group("args")
        named = _NAME.search(args)
        if named:
            name = (named.group("braced") or named.group("bare")).strip()
        else:
            source = _SOURCE.search(args)
            if not source:
                continue
            name = (source.group("braced") or source.group("bare")).strip()
        if not name.startswith("$"):
            names.add(name)
    return names


def _all_constraint_clocks() -> dict[str, set[str]]:
    files = sorted(p for p in _CONSTRAINTS.iterdir() if p.suffix in (".xdc", ".sdc"))
    return {p.name: constraint_clock_names(p.read_text(encoding="utf-8", errors="replace"))
            for p in files}


def _technical_clocks() -> list[str]:
    doc = yaml.safe_load(_REQUIREMENTS.read_text(encoding="utf-8"))
    return [c["name"] for c in doc["technical"]["clocks"]]


def test_the_parser_reads_named_and_unnamed_clocks():
    """Positive control: the extraction this guard relies on."""
    text = (
        "create_clock -name sample_clk -period 2.5 [get_ports sample_clk_i]\n"
        "create_clock -period 33.333 [get_ports tck_i]\n"
        "create_clock -name {altera_reserved_tck} -period 33.333 $p\n"
        "create_clock -quiet -name $var -period 1 $src\n"
        "# create_clock -name commented_out -period 1 [get_ports x]\n"
    )
    assert constraint_clock_names(text) == {"sample_clk", "tck_i", "altera_reserved_tck"}


def test_the_guard_reads_real_clocks_on_both_sides():
    """Not vacuous: a technical clock exists, and the constraints create clocks."""
    assert _technical_clocks(), "requirements.yml technical.clocks is empty"
    found = set().union(*_all_constraint_clocks().values())
    assert "tck_i" in found, found


def test_every_technical_clock_names_a_constraint_clock():
    by_file = _all_constraint_clocks()
    created = set().union(*by_file.values())
    missing = [name for name in _technical_clocks() if name not in created]
    assert missing == [], (
        f"requirements.yml technical.clocks names {missing}, but no constraint "
        f"file creates a clock of that name (created, per file: {by_file}). rr "
        "judges each fmax floor against the clock STA reports under exactly "
        "this name, so the floor cannot be judged and the impl is refused."
    )
