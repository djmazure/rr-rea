# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P2.34 — on UltraScale+ the JTAG clock is on BSCANE2 INTERNAL_TCK.

Field report (2026-11-12, Vivado 2025.2, Zynq UltraScale+, rr-rea 1.12.4):
the post-route signoff (RTL-P2.1382) refused every REA build, check_timing
no_clock naming one pin, <rea>/u_bscane2/INTERNAL_TCK. Reproduced on Vivado
2024.1 with the routed kv260 rea_source_demo (xck26), 2026-11-25:

  * BSCANE2 is IS_SEQUENTIAL there. CAPTURE/SHIFT/UPDATE/SEL are clock-to-Q
    arcs of the hidden pin INTERNAL_TCK, and INTERNAL_TCK -> TCK is a
    combinational arc. rr_rea_scoped.xdc clocks u_top/tck_i only, so
    INTERNAL_TCK has no clock and the paths into the tck_i registers are
    untimed.
  * The REA-P2.19 bound (set_max_delay -from those outputs) raises CRITICAL
    WARNING Constraints 18-515 six times there and cuts the paths into
    datapath-only segments.
  * A second clock of the same period on INTERNAL_TCK is "No Common Clock,
    Timed (unsafe)". Re-declaring the tck_i clock (same name) at INTERNAL_TCK
    gives one clock that propagates to tck_i: 0 no_clock pins, the BSCANE2
    paths timed by it, classification Clean.
  * On 7-series (zybo_z7_20 dcp) the BSCANE2 is not sequential and has no
    INTERNAL_TCK. An empty object list makes create_clock / set_max_delay fail
    with [Vivado 12-4739] unless the command is -quiet; a get_pins that
    matches nothing raises [Vivado 12-508].

This test runs the two shipped XDC files, in ip.yml order, in a real Tcl
interpreter with the Vivado commands stubbed to those measured behaviours, for
each family, and checks the resulting clocks, bounds and messages. The routed
builds are the proof; this keeps the family guard from rotting unnoticed.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
TCLSH = shutil.which("tclsh") or shutil.which("tclsh8.6")
BSCAN_OUTPUTS = ["CAPTURE", "SEL", "SHIFT", "TDI", "TMS", "UPDATE"]

pytestmark = pytest.mark.skipif(TCLSH is None, reason="REA-T3.5: tclsh not installed")

# One REA instance. The rr_rea_top file sees its ports as get_ports; the
# wrapper file sees the same net as the hierarchical pin u_top/tck_i.
# ::seq is BSCANE2's IS_SEQUENTIAL; ::pins the pins that exist on the family.
_STUBS = r"""
set ::scope top
set ::clocks [dict create]
set ::bounds {}
set ::msgs {}
proc _flag {args name} { return [expr {[lsearch -exact $args $name] >= 0}] }
proc _opt {args name} {
    set i [lsearch -exact $args $name]
    if {$i < 0} { return "" }
    return [lindex $args [expr {$i + 1}]]
}
proc get_ports {args} {
    set p [lindex $args end]
    if {$p eq "tck_i"} { return u_top/tck_i }
    return u_top/$p
}
proc get_cells {args} {
    if {[_flag $args -hierarchical]} { return u_top/u_cdc_x/s1_reg }
    return [lindex $args end]
}
proc get_pins {args} {
    set out {}
    foreach p [lindex $args end] {
        if {[lsearch -exact $::pins $p] >= 0} { lappend out $p } elseif {![_flag $args -quiet]} {
            lappend ::msgs "12-508 No pins matched '$p'"
        }
    }
    return $out
}
proc get_clocks {args} {
    set obj [_opt $args -of_objects]
    if {$obj eq ""} { return [dict keys $::clocks] }
    set src [lindex $obj 0]
    dict for {name c} $::clocks {
        if {[dict get $c src] eq $src} { return $name }
        if {[dict get $c src] eq "u_bscane2/INTERNAL_TCK" && $src eq "u_top/tck_i"} { return $name }
    }
    if {![_flag $args -quiet]} { lappend ::msgs "12-1008 No clocks found" }
    return {}
}
proc get_property {args} {
    set quiet [_flag $args -quiet]
    set prop [lindex $args end-1]
    set objs [lindex $args end]
    if {[llength $objs] == 0} {
        if {$quiet} { return {} }
        error "get_property: no objects"
    }
    if {$prop eq "IS_SEQUENTIAL"} { return $::seq }
    if {$prop eq "PERIOD"} { return [dict get $::clocks $objs period] }
    return {}
}
proc create_clock {args} {
    set quiet [_flag $args -quiet]
    set objs [lindex $args end]
    if {[llength $objs] == 0} {
        if {!$quiet} { lappend ::msgs "12-4739 create_clock: No valid object(s) found" }
        return
    }
    set name [_opt $args -name]
    if {$name eq ""} { set name [lindex $objs 0] }
    if {[dict exists $::clocks $name] && !$quiet} {
        lappend ::msgs "18-619 overwriting clock $name"
    }
    dict set ::clocks $name [dict create src [lindex $objs 0] period [_opt $args -period]]
}
proc set_max_delay {args} {
    set quiet [_flag $args -quiet]
    set from [_opt $args -from]
    if {[lsearch -exact $args -from] >= 0 && [llength $from] == 0} {
        if {!$quiet} { lappend ::msgs "12-4739 set_max_delay: No valid object(s) found for -from" }
        return
    }
    lappend ::bounds [list [lindex [lsearch -inline -not -all $args -*] 0] $from]
}
"""


def _xdc_order() -> list[tuple[str, str]]:
    """(ref, path) of every Xilinx scoped XDC, in the order rr reads them."""
    manifest = yaml.safe_load((REPO / "ip.yml").read_text(encoding="utf-8"))
    out = []
    for entry in manifest["build"]["sources"]["xdc"]:
        if isinstance(entry, str):
            out.append(("rr_rea_top", entry))
        else:
            out.append((entry["ref"], entry["path"]))
    return out


def _apply(seq: int, pins: list[str], xdc: dict[str, Path] | None = None) -> dict:
    """Source the shipped XDC files in ip.yml order; return clocks, bounds, msgs.

    ``xdc`` maps an ip.yml path to a file read in its place (a mutated copy).
    """
    body = []
    for _ref, rel in _xdc_order():
        text = (xdc or {}).get(rel, REPO / rel).read_text(encoding="utf-8")
        body.append(f"# --- {rel}\n{text}")
    dump = r"""
dict for {n c} $::clocks { puts "CLOCK|$n|[dict get $c src]|[dict get $c period]" }
foreach b $::bounds { puts "BOUND|[lindex $b 0]|[lindex $b 1]" }
foreach m $::msgs { puts "MSG|$m" }
"""
    script = (f"set ::seq {seq}\nset ::pins {{{' '.join(pins)}}}\n{_STUBS}\n"
              + "\n".join(body) + "\n" + dump)
    # Run the script as a FILE, never on stdin: tclsh reading stdin prints an
    # error and goes on to the next command, exiting 0, so a broken XDC would
    # evaluate "clean". As a file, the first uncaught error stops tclsh with
    # exit 1. Every expected Vivado message goes to ::msgs on stdout, so
    # anything on stderr is an evaluation error too.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "rea_xdc_harness.tcl"
        path.write_text(script, encoding="utf-8")
        proc = subprocess.run([TCLSH, str(path)], capture_output=True, stdin=subprocess.DEVNULL,
                              text=True, errors="replace", timeout=30)
    assert proc.returncode == 0, (
        f"the shipped XDC fails to evaluate (rc {proc.returncode}):\n"
        f"{proc.stdout}\n{proc.stderr}")
    assert not proc.stderr, f"the shipped XDC wrote to stderr:\n{proc.stderr}"
    out: dict = {"clocks": {}, "bounds": [], "msgs": []}
    for line in proc.stdout.splitlines():
        kind, _, rest = line.partition("|")
        if kind == "CLOCK":
            name, src, period = rest.split("|")
            out["clocks"][name] = {"src": src, "period": float(period)}
        elif kind == "BOUND":
            value, pins_ = rest.split("|")
            out["bounds"].append((float(value), sorted(pins_.split())))
        elif kind == "MSG":
            out["msgs"].append(rest)
    return out


def _tck_period() -> float:
    text = (REPO / "constraints" / "rr_rea_scoped.xdc").read_text(encoding="utf-8")
    m = re.search(r"^create_clock\s+-period\s+([\d.]+)\s+\[get_ports tck_i\]", text, re.M)
    assert m, "rr_rea_scoped.xdc no longer clocks tck_i"
    return float(m.group(1))


_COMMON = ["u_top/tck_i", "u_top/sample_clk_i"]
_OUT_PINS = [f"u_bscane2/{p}" for p in BSCAN_OUTPUTS] + ["u_bscane2/TCK", "u_bscane2/TDO"]
USPLUS = dict(seq=1, pins=_COMMON + _OUT_PINS + ["u_bscane2/INTERNAL_TCK", "u_bscane2/INTERNAL_TDI"])
SERIES7 = dict(seq=0, pins=_COMMON + _OUT_PINS)


def _bscan_bounds(res: dict) -> list:
    return [b for b in res["bounds"] if any(p.startswith("u_bscane2/") for p in b[1])]


def test_usplus_jtag_clock_is_the_tck_i_clock_sourced_at_internal_tck():
    res = _apply(**USPLUS)
    assert len(res["clocks"]) == 1, (
        "UltraScale+ must end with ONE JTAG clock: a second clock on "
        f"INTERNAL_TCK is 'No Common Clock, Timed (unsafe)': {res['clocks']}")
    (name, clk), = res["clocks"].items()
    assert clk["src"] == "u_bscane2/INTERNAL_TCK", (
        "INTERNAL_TCK carries no clock on UltraScale+: check_timing no_clock "
        f"lists it and the RTL-P2.1382 signoff refuses the build: {res['clocks']}")
    assert name == "u_top/tck_i", f"the tck_i clock was renamed: {name}"
    assert clk["period"] == pytest.approx(_tck_period())


def test_usplus_has_no_bound_from_the_bscane2_outputs():
    res = _apply(**USPLUS)
    assert not _bscan_bounds(res), (
        "on UltraScale+ the BSCANE2 outputs are not startpoints: a "
        "set_max_delay -from them raises Constraints 18-515 and turns the "
        f"clock-timed paths into datapath-only segments: {_bscan_bounds(res)}")


def test_usplus_and_7series_raise_no_object_messages():
    for family, cfg in (("UltraScale+", USPLUS), ("7-series", SERIES7)):
        res = _apply(**cfg)
        assert not res["msgs"], (
            f"{family}: the shipped XDC raises {res['msgs']} (12-4739 = an "
            "empty object list, 12-508 = a pin that does not exist there)")


def test_7series_keeps_the_tck_i_clock_and_the_p2_19_bound():
    res = _apply(**SERIES7)
    assert res["clocks"] == {"u_top/tck_i": {"src": "u_top/tck_i", "period": _tck_period()}}, (
        f"7-series JTAG clock changed: {res['clocks']}")
    bounds = _bscan_bounds(res)
    assert bounds == [(pytest.approx(_tck_period() / 2, abs=0.001),
                       sorted(f"u_bscane2/{p}" for p in BSCAN_OUTPUTS))], (
        f"7-series lost the REA-P2.19 bound on the six BSCANE2 outputs: {bounds}")


def test_usplus_without_internal_tck_is_loud_not_silent():
    pins = [p for p in USPLUS["pins"] if p != "u_bscane2/INTERNAL_TCK"]
    res = _apply(seq=1, pins=pins)
    assert any(m.startswith("12-508") and "INTERNAL_TCK" in m for m in res["msgs"]), (
        "a sequential BSCANE2 with no INTERNAL_TCK pin left the JTAG clock off "
        f"it WITHOUT a message: the guard dropped silently: {res}")


def test_wrapper_xdc_uses_only_commands_vivado_xdc_accepts():
    rel = "constraints/rr_rea_xilinx7_scoped.xdc"
    text = re.sub(r"\\\n", " ", (REPO / rel).read_text(encoding="utf-8"))
    heads = {ln.split()[0] for ln in text.splitlines()
             if ln.strip() and not ln.strip().startswith("#")}
    assert heads <= {"set", "create_clock", "set_max_delay"}, (
        f"{rel}: {heads}; Vivado's XDC rejects control flow such as `if` "
        "(Designutils 20-1307) and skips it")


def test_spec_names_the_jtag_clock_pin_on_each_family():
    spec = (REPO / "SPEC.md").read_text(encoding="utf-8")
    m = re.search(r"\*\*Which pin carries the JTAG clock \(REA-P2\.34\)\.\*\*(.*?)\n\*\*", spec, re.S)
    assert m, "SPEC.md has no 'Which pin carries the JTAG clock' section"
    rows = {r.split("|")[1].strip(): r for r in m.group(1).splitlines()
            if r.startswith("| ") and not r.startswith("| Family") and not r.startswith("|---")}
    assert set(rows) >= {"7-series", "UltraScale+"}, rows.keys()
    assert "`u_top/tck_i`" in rows["7-series"].split("|")[3], rows["7-series"]
    assert "`INTERNAL_TCK`" in rows["UltraScale+"].split("|")[3], rows["UltraScale+"]


def test_harness_fails_on_a_tcl_evaluation_error(tmp_path):
    # Review finding on REA-P2.34: tclsh reading stdin exits 0 when a command
    # errors, so a broken XDC evaluated "clean". This mutation (the land
    # reviewer's) makes the 7-series branch raise "get_property: no objects"
    # and leaves rr_rea_tck_src undefined; the harness must report it.
    rel = "constraints/rr_rea_xilinx7_scoped.xdc"
    text = (REPO / rel).read_text(encoding="utf-8")
    good = "[get_pins u_bscane2/INTERNAL_TCK] : {}}"
    assert text.count(good) == 1, f"{rel}: the 7-series clock-source branch moved"
    bad = tmp_path / "rr_rea_xilinx7_scoped.xdc"
    bad.write_text(text.replace(good, "[get_pins u_bscane2/INTERNAL_TCK] : [get_property PERIOD {}]}"),
                   encoding="utf-8")
    with pytest.raises(AssertionError, match="get_property: no objects"):
        _apply(**SERIES7, xdc={rel: bad})
