# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P3.19 — the contract declares the IP boundary, and sub-block REQs live
in their own block contracts.

WHY THIS EXISTS. The contract audit (run 20261113T023001Z, repeated every
night since) found two shape defects in requirements.yml:

  * the root contract had no ``port_contract`` and no ``parameters``, so
    nothing declared rr_rea_top's ports or generics, and ``rr sim
    contract-check`` had nothing to compare with the RTL;
  * the REQs of six sub-blocks (dpram, jtag_iface, cdc, capture_fsm,
    trig_xbar, axi4lite) sat flat in the rr_rea_top contract, naming those
    blocks' ports (clk_b_i, dout_b_o, wr_ptr_o, toggle_a_i, awvalid_i ...) as
    if they were IP boundary ports.

The fix declares the boundary and moves those REQs into
``requirements/<block>.yml`` files, each with its own port_contract, that the
root inherits. These guards keep both true: a port or generic changed in the
RTL without the contract, a block REQ moved back into the root, or a block
contract whose ports drift from its entity, fails here.

Revision after the landing review of 9375909:

  * each block contract is checked by the ``rr sim contract-check`` CLI on
    the contract file as it is, not on an extracted copy of the entity. The
    copy hid that requirements/cdc_pulse_xfer.yml pinned a file whose first
    entity was rr_rea_sync_word, so rr itself exited 1 on that contract;
  * a generic's TYPE is compared, and a string default is compared with its
    case: rr_rea_top tests G_REG_IFACE = "jtag" case-sensitively, so a
    "JTAG" default is a different core;
  * a REQ declared in the root and tagged only by benches whose DUT is a
    block with its own contract fails, whatever BLOCKS lists. REA-REQ-410..413
    sat in the root while only rr_rea_capture_fsm benches tagged them.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import yaml

from routertl_core.hdl_ports import parse_generics, parse_top_name
from sdk.cli.requirements import load_requirements

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "requirements.yml"
BENCHES = REPO / "sim" / "cocotb" / "tests"

# Block contract -> (entity, HDL file, the REQ ids that live there). A literal
# on purpose: the set is the decision REA-P3.19 made, not something derived
# from the files this test checks. test_no_root_req_is_tested_only_on_a_block
# is the derived check beside it.
BLOCKS = {
    "dpram": ("rr_rea_dpram", "rtl/rr_rea_dpram.vhd",
              {"REA-REQ-200", "REA-REQ-201", "REA-REQ-202"}),
    "jtag_iface": ("rr_rea_jtag_iface", "rtl/rr_rea_jtag_iface.vhd",
                   {"REA-REQ-001", "REA-REQ-002", "REA-REQ-003",
                    "REA-REQ-968"}),
    "cdc_sync_word": ("rr_rea_sync_word", "rtl/rr_rea_cdc.vhd",
                      {"REA-REQ-020"}),
    "cdc_pulse_xfer": ("rr_rea_pulse_xfer", "rtl/rr_rea_pulse_xfer.vhd",
                       {"REA-REQ-021"}),
    "capture_fsm": ("rr_rea_capture_fsm", "rtl/rr_rea_capture_fsm.vhd",
                    {"REA-REQ-100", "REA-REQ-101", "REA-REQ-102",
                     "REA-REQ-103", "REA-REQ-104", "REA-REQ-105",
                     "REA-REQ-106", "REA-REQ-107", "REA-REQ-302",
                     "REA-REQ-320", "REA-REQ-321", "REA-REQ-322",
                     "REA-REQ-324", "REA-REQ-325", "REA-REQ-326",
                     "REA-REQ-327", "REA-REQ-400", "REA-REQ-401",
                     "REA-REQ-410", "REA-REQ-411", "REA-REQ-412",
                     "REA-REQ-413", "REA-REQ-500", "REA-REQ-501",
                     "REA-REQ-600", "REA-REQ-601", "REA-REQ-602",
                     "REA-REQ-603", "REA-REQ-604", "REA-REQ-605",
                     "REA-REQ-606", "REA-REQ-610", "REA-REQ-611",
                     "REA-REQ-620", "REA-REQ-621", "REA-REQ-630",
                     "REA-REQ-960"}),
    "trig_xbar": ("rr_rea_trig_xbar", "rtl/rr_rea_trig_xbar.vhd",
                  {"REA-REQ-402"}),
    "axi4lite": ("rr_rea_axi4lite", "rtl/rr_rea_axi4lite.vhd",
                 {"REA-REQ-903", "REA-REQ-904", "REA-REQ-905",
                  "REA-REQ-906", "REA-REQ-907"}),
}


def _raw(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _local_ids(raw: dict) -> set[str]:
    return {r["id"] for r in raw.get("functional_contract") or []}


def _norm_type(value) -> str:
    # VHDL type names are case-insensitive.
    return " ".join(str(value).split()).lower()


def _norm_default(value, vhdl_type) -> str:
    """A default as the elaborated core sees it.

    A string generic keeps its case: rr_rea_top compares G_REG_IFACE with
    "jtag" case-sensitively, so "JTAG" selects the external door. Only the
    surrounding quotes are dropped (the contract writes jtag, the HDL
    "jtag"). Any other default (an integer, a boolean, an enumeration
    literal) is case-insensitive in VHDL, so it is lowercased: the contract's
    YAML false and the HDL's false are the same value."""
    text = str(value).strip()
    if _norm_type(vhdl_type) == "string":
        if len(text) >= 2 and text[0] == text[-1] == '"':
            text = text[1:-1]
        return text
    return text.lower()


def _same_text(a, b) -> bool:
    return a is not None and b is not None and " ".join(str(a).split()) == " ".join(str(b).split())


def _parameter_drift(declared, hdl_generics) -> list[str]:
    """Differences in NAMES and DEFAULTS between a contract's parameters and
    the entity's generics: a generic the contract lacks, a parameter the
    entity lacks, or a different default (a string default with its case)."""
    got = {p.name: p for p in declared}
    drift = []
    for g in hdl_generics:
        want = _norm_default(g.default, g.type)
        p = got.get(g.name)
        if p is None:
            drift.append(f"generic {g.name} ({g.type}, default {want}) is not declared")
            continue
        have = _norm_default(p.default, g.type)
        if have != want:
            drift.append(f"generic {g.name}: declared default {have}, HDL {want}")
    names = {g.name for g in hdl_generics}
    drift += [f"parameter {n} is not a generic of the entity" for n in got if n not in names]
    return drift


def _parameter_type_drift(declared, hdl_generics) -> list[str]:
    """A parameter whose declared TYPE differs from the generic's.

    A positive -> natural retype admits 0, which an entity built on
    ``G_SAMPLE_W - 1 downto 0`` cannot take; the contract must follow it."""
    got = {p.name: p for p in declared}
    return [f"generic {g.name}: declared type {got[g.name].type}, HDL {g.type}"
            for g in hdl_generics
            if g.name in got and _norm_type(got[g.name].type) != _norm_type(g.type)]


def _contract_check(*args: str) -> tuple[int, str, dict | None]:
    """Run the rr CLI: the tool the contract audit and a consumer run."""
    rr = shutil.which("rr")
    assert rr, "contract check: rr is not on PATH"
    env = dict(os.environ, RR_NO_HINTS="1", RR_NO_PYTHON_DEPRECATION_WARNING="1")
    proc = subprocess.run([rr, "sim", "contract-check", *args],
                          cwd=REPO, capture_output=True, text=True,
                          timeout=300, env=env)
    doc = None
    if "{" in proc.stdout:
        try:
            doc = json.loads(proc.stdout[proc.stdout.index("{"):])
        except ValueError:
            doc = None
    return proc.returncode, proc.stdout + proc.stderr, doc


_TOP_RE = re.compile(r"""\btop_level\s*=\s*["'](\w+)["']""")
_REQUIRES_RE = re.compile(r"@requires\(([^)]*)\)")


def _bench_duts() -> dict[str, set[str]]:
    """REQ id -> the DUT entities of every cocotb bench file that tags it.

    A bench names its DUT as ``top_level="..."`` in its run_simulation call.
    A file whose DUT cannot be read counts as "?", which never makes a REQ
    block-only."""
    duts: dict[str, set[str]] = {}
    for bench in sorted(BENCHES.glob("test_*.py")):
        text = bench.read_text(encoding="utf-8", errors="ignore")
        tops = set(_TOP_RE.findall(text)) or {"?"}
        for args in _REQUIRES_RE.findall(text):
            for rid in re.findall(r"REA-REQ-\d+", args):
                duts.setdefault(rid, set()).update(tops)
    return duts


def test_root_port_contract_matches_rr_rea_top():
    rc, out, _doc = _contract_check(str(REPO), "--fail-undeclared")
    assert rc == 0, (
        "root port_contract does not match rr_rea_top "
        f"(rr sim contract-check --fail-undeclared rc={rc}):\n{out}")


def test_root_parameters_match_rr_rea_top_generics():
    generics = parse_generics(REPO / "rtl" / "rr_rea_top.vhd")
    assert generics, "root parameters check: no generics parsed from rr_rea_top"
    drift = _parameter_drift(load_requirements(ROOT).parameters, generics)
    assert not drift, (
        "root parameters do not match the rr_rea_top generics:\n  "
        + "\n  ".join(drift))


def test_root_parameter_types_match_rr_rea_top_generics():
    generics = parse_generics(REPO / "rtl" / "rr_rea_top.vhd")
    assert generics, "root parameter types check: no generics parsed from rr_rea_top"
    drift = _parameter_type_drift(load_requirements(ROOT).parameters, generics)
    assert not drift, (
        "root parameter types do not match the rr_rea_top generics:\n  "
        + "\n  ".join(drift))


def test_sub_block_reqs_live_in_their_block_contract():
    root_raw = _raw(ROOT)
    inherit = root_raw.get("inherit") or []
    root_local = _local_ids(root_raw)
    sources = {r.id: r.source for r in load_requirements(ROOT).functional_contract}
    problems = []
    for key, (entity, _hdl, ids) in BLOCKS.items():
        rel = f"./requirements/{key}.yml"
        path = REPO / "requirements" / f"{key}.yml"
        if rel not in inherit:
            problems.append(f"{rel} is not in the root inherit list")
        if not path.is_file():
            problems.append(f"{rel} does not exist")
            continue
        raw = _raw(path)
        if raw.get("ip") != entity:
            problems.append(f"{rel}: ip is {raw.get('ip')!r}, not {entity}")
        if _local_ids(raw) != ids:
            problems.append(f"{rel}: holds {sorted(_local_ids(raw))}, expected {sorted(ids)}")
        for rid in sorted(ids & root_local):
            problems.append(f"{rid} is still declared in the root requirements.yml")
        for rid in sorted(ids):
            if sources.get(rid) != rel:
                problems.append(f"{rid} reaches the root from {sources.get(rid)!r}, not {rel}")
    assert not problems, (
        "sub-block REQ not in its block contract:\n  " + "\n  ".join(problems))


def test_no_root_req_is_tested_only_on_a_block():
    """Derived, not a census: a REQ in the root whose every tagging bench
    drives a block that has its own contract belongs in that block's
    contract. A REQ also tagged on rr_rea_top, a wrapper or a harness may
    stay in the root."""
    blocks = {entity: key for key, (entity, _hdl, _ids) in BLOCKS.items()}
    duts = _bench_duts()
    assert len(duts) > 100, f"read only {len(duts)} tagged REQs: bench parser drift?"
    problems = []
    for rid in sorted(_local_ids(_raw(ROOT))):
        tops = duts.get(rid, set())
        if tops and tops <= blocks.keys():
            homes = " or ".join(sorted(f"requirements/{blocks[t]}.yml" for t in tops))
            problems.append(f"{rid} is tagged only on {sorted(tops)}: declare it in {homes}")
    assert not problems, (
        "root REQ tested only on a sub-block:\n  " + "\n  ".join(problems))


def test_block_port_contracts_match_their_entities():
    """Each block contract, as rr itself checks it: its pinned hdl_file is
    the block's file and declares the block's entity FIRST (rr reads that
    one), ``rr sim contract-check --fail-undeclared`` passes on it, and its
    parameters match the entity's generics in name, default and type."""
    problems = []
    for key, (entity, hdl, _ids) in BLOCKS.items():
        rel = f"requirements/{key}.yml"
        path = REPO / rel
        if not path.is_file():
            problems.append(f"{rel} does not exist")
            continue
        req = load_requirements(path)
        pinned = (path.parent / str(req.hdl_file)).resolve()
        if pinned != (REPO / hdl).resolve():
            problems.append(f"{key}: hdl_file {req.hdl_file!r} is not {hdl}")
        # rr checks the FIRST entity of the pinned file.
        top = parse_top_name(pinned) if pinned.is_file() else None
        if top != entity:
            problems.append(f"{key}: hdl_file {req.hdl_file} declares {top!r} first, "
                            f"and rr checks that entity, not {entity}")
        rc, out, doc = _contract_check("--requirements", rel, "--hdl-root", "rtl",
                                       "--fail-undeclared", "--json")
        if rc != 0 or doc is None:
            problems.append(f"{key}: rr sim contract-check --requirements {rel} "
                            f"--hdl-root rtl --fail-undeclared rc={rc}:\n{out}")
            continue
        # rr cannot reduce a width that calls a package function (max_nat in
        # the capture FSM's qual_* ports) and reports it unchecked, not wrong.
        # Such a width passes only when it is the HDL expression verbatim.
        for report in doc["data"]["ip_reports"]:
            for issue in report["issues"]:
                m = re.search(r"declared width '([^']*)' and HDL width '([^']*)'",
                              issue["message"])
                if (issue["category"] == "scalar-width-unchecked" and m
                        and _same_text(m[1], m[2])):
                    continue
                problems.append(f"{key}: [{issue['category']}] {issue['message']}")
        if pinned.is_file():
            generics = parse_generics(pinned)
            problems += [f"{key}: {d}" for d in
                         _parameter_drift(req.parameters, generics)
                         + _parameter_type_drift(req.parameters, generics)]
    assert not problems, (
        "block contract does not match its entity:\n  " + "\n  ".join(problems))
