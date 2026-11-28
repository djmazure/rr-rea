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
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import yaml

from routertl_core.hdl_ports import parse_and_classify, parse_generics
from sdk.cli.requirements import load_requirements
from sdk.engine.contract_check import (
    ContractReport,
    check_contract,
    escalate_undeclared,
)

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "requirements.yml"
PKG = REPO / "rtl" / "rr_rea_pkg.vhd"

# Block contract -> (entity, HDL file, the REQ ids that live there). A literal
# on purpose: the set is the decision REA-P3.19 made, not something derived
# from the files this test checks.
BLOCKS = {
    "dpram": ("rr_rea_dpram", "rtl/rr_rea_dpram.vhd",
              {"REA-REQ-200", "REA-REQ-201", "REA-REQ-202"}),
    "jtag_iface": ("rr_rea_jtag_iface", "rtl/rr_rea_jtag_iface.vhd",
                   {"REA-REQ-001", "REA-REQ-002", "REA-REQ-003"}),
    "cdc_sync_word": ("rr_rea_sync_word", "rtl/rr_rea_cdc.vhd",
                      {"REA-REQ-020"}),
    "cdc_pulse_xfer": ("rr_rea_pulse_xfer", "rtl/rr_rea_cdc.vhd",
                       {"REA-REQ-021"}),
    "capture_fsm": ("rr_rea_capture_fsm", "rtl/rr_rea_capture_fsm.vhd",
                    {"REA-REQ-100", "REA-REQ-101", "REA-REQ-102",
                     "REA-REQ-103", "REA-REQ-104", "REA-REQ-105",
                     "REA-REQ-106", "REA-REQ-107", "REA-REQ-400",
                     "REA-REQ-401", "REA-REQ-500", "REA-REQ-501",
                     "REA-REQ-610", "REA-REQ-611", "REA-REQ-620",
                     "REA-REQ-621", "REA-REQ-630", "REA-REQ-960"}),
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


def _norm_default(value) -> str:
    return str(value).strip().strip('"').lower()


def _same_text(a, b) -> bool:
    return a is not None and b is not None and " ".join(str(a).split()) == " ".join(str(b).split())


def _parameter_drift(declared, hdl_generics) -> list[str]:
    """Differences between a contract's parameters and the entity's generics."""
    want = [(g.name, _norm_default(g.default)) for g in hdl_generics]
    got = [(p.name, _norm_default(p.default)) for p in declared]
    drift = []
    for name, value in want:
        match = [v for n, v in got if n == name]
        if not match:
            drift.append(f"generic {name} (default {value}) is not declared")
        elif match[0] != value:
            drift.append(f"generic {name}: declared default {match[0]}, HDL {value}")
    for name, _ in got:
        if name not in {n for n, _ in want}:
            drift.append(f"parameter {name} is not a generic of the entity")
    return drift


def _entity_only(hdl: Path, entity: str, out_dir: Path) -> Path:
    """Write the declaration of ``entity`` alone to ``out_dir``.

    rr's HDL parser reads the FIRST entity of a file, and rtl/rr_rea_cdc.vhd
    declares three, so each block entity is checked from its own copy."""
    text = hdl.read_text(encoding="utf-8")
    m = re.search(rf"^entity\s+{entity}\s+is\b.*?^end\s+entity\s*;",
                  text, re.IGNORECASE | re.MULTILINE | re.DOTALL)
    assert m, f"block contract check: entity {entity} not found in {hdl}"
    path = out_dir / f"{entity}.vhd"
    path.write_text(m.group(0) + "\n", encoding="utf-8")
    return path


def test_root_port_contract_matches_rr_rea_top():
    rr = shutil.which("rr")
    assert rr, "root port_contract check: rr is not on PATH"
    proc = subprocess.run(
        [rr, "sim", "contract-check", str(REPO), "--fail-undeclared"],
        cwd=REPO, capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, (
        "root port_contract does not match rr_rea_top "
        f"(rr sim contract-check --fail-undeclared rc={proc.returncode}):\n"
        f"{proc.stdout}\n{proc.stderr}")


def test_root_parameters_match_rr_rea_top_generics():
    generics = parse_generics(REPO / "rtl" / "rr_rea_top.vhd")
    assert generics, "root parameters check: no generics parsed from rr_rea_top"
    drift = _parameter_drift(load_requirements(ROOT).parameters, generics)
    assert not drift, (
        "root parameters do not match the rr_rea_top generics:\n  "
        + "\n  ".join(drift))


def test_sub_block_reqs_live_in_their_block_contract():
    root_raw = _raw(ROOT)
    inherit = root_raw.get("inherit") or []
    root_local = _local_ids(root_raw)
    sources = {r.id: r.source for r in load_requirements(ROOT).functional_contract}
    problems = []
    for key, (entity, hdl, ids) in BLOCKS.items():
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
        if (path.parent / str(raw.get("hdl_file"))).resolve() != (REPO / hdl).resolve():
            problems.append(f"{rel}: hdl_file {raw.get('hdl_file')!r} is not {hdl}")
        if _local_ids(raw) != ids:
            problems.append(f"{rel}: holds {sorted(_local_ids(raw))}, expected {sorted(ids)}")
        for rid in sorted(ids & root_local):
            problems.append(f"{rid} is still declared in the root requirements.yml")
        for rid in sorted(ids):
            if sources.get(rid) != rel:
                problems.append(f"{rid} reaches the root from {sources.get(rid)!r}, not {rel}")
    assert not problems, (
        "sub-block REQ not in its block contract:\n  " + "\n  ".join(problems))


def test_block_port_contracts_match_their_entities(tmp_path):
    problems = []
    for key, (entity, hdl, _ids) in BLOCKS.items():
        path = REPO / "requirements" / f"{key}.yml"
        if not path.is_file():
            problems.append(f"requirements/{key}.yml does not exist")
            continue
        req = load_requirements(path)
        only = _entity_only(REPO / hdl, entity, tmp_path)
        parsed = parse_and_classify(only, package_paths=[PKG])
        report = escalate_undeclared(ContractReport(
            ip=req.ip, requirements_path=path, hdl_paths=(only,),
            issues=tuple(check_contract(req, parsed, case_insensitive=True))))
        # rr cannot reduce a width that calls a package function (max_nat in
        # the capture FSM's qual_* ports) and reports it unchecked, not wrong.
        # Such a width passes only when it is the HDL expression verbatim.
        declared_w = {s.name: s.width for s in req.port_contract.scalars}
        hdl_w = {p.name: p.width for p in parsed.scalars}
        for issue in report.issues:
            name = re.search(r"scalar '(\w+)'", issue.message)
            if (issue.category == "scalar-width-unchecked" and name
                    and _same_text(declared_w.get(name[1]), hdl_w.get(name[1]))):
                continue
            problems.append(f"{key}: [{issue.category}] {issue.message}")
        problems += [f"{key}: {d}" for d in _parameter_drift(req.parameters, parsed.generics)]
    assert not problems, (
        "block contract does not match its entity:\n  " + "\n  ".join(problems))
