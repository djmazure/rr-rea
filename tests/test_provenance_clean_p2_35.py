# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P2.35 — the shipped tree names no third-party origin and no other licence.

Up to 1.15.4, rtl/rr_rea_jtag_intel.vhd said it was ported from another
project's Verilog TAP shim, under that project's Apache-2.0 licence. That
dependency was backed out (RTL-D.257) and 1.15.5 replaced the architecture
with one written from Intel's Virtual JTAG documentation. These two tests keep
the attribution from coming back:

* no git-tracked file names that project, its file or its author, except a
  file called CHANGELOG*, which may record history;
* every rtl/*.vhd carries one SPDX licence line, MIT, and names no Apache
  licence.

The scan reads ``git ls-files`` at this repository's own top level, so it sees
exactly what a clone (and the registry upload) carries, and never an untracked
scratch file. The needles are assembled from fragments so this file does not
match itself.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# Lower-case needles, split so the literal never appears in this file.
NEEDLES = tuple(
    "".join(parts)
    for parts in (
        ("fpga", "cap"),       # the project name, any version or casing
        ("fc", "apz"),         # its package / CLI name
        ("capo", "ssio"),      # its author
        ("bar", "d0"),         # its author's handle
    )
)
APACHE = "apa" + "che"

SPDX = re.compile(r"SPDX-License-Identifier:\s*(\S+)")


def _tracked_files() -> list[Path]:
    top = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=REPO, capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert Path(top).resolve() == REPO.resolve(), (
        f"git top level is {top}, not this repo ({REPO}); the scan would "
        "read another tree")
    out = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=REPO, capture_output=True, check=True,
    ).stdout
    files = [REPO / p.decode() for p in out.split(b"\0") if p]
    return [f for f in files if f.is_file()]


def test_no_third_party_attribution_outside_changelog():
    files = _tracked_files()
    rels = {f.relative_to(REPO).as_posix() for f in files}
    # Anti-vacuity: the scan must see the file the attribution lived in.
    assert "rtl/rr_rea_jtag_intel.vhd" in rels, sorted(rels)[:20]
    assert len(files) > 50, f"only {len(files)} tracked files seen"

    hits = []
    for f in files:
        if f.name.upper().startswith("CHANGELOG"):
            continue
        text = f.read_bytes().decode("utf-8", errors="replace").lower()
        for lineno, line in enumerate(text.splitlines(), 1):
            for needle in NEEDLES:
                if needle in line:
                    hits.append(
                        f"{f.relative_to(REPO).as_posix()}:{lineno}: {needle}")
    assert not hits, (
        "third-party attribution found outside CHANGELOG (REA-P2.35):\n  "
        + "\n  ".join(hits))


def test_shipped_rtl_carries_only_the_mit_header():
    rtl = sorted((REPO / "rtl").glob("*.vhd"))
    names = {p.name for p in rtl}
    assert "rr_rea_jtag_intel.vhd" in names, sorted(names)

    bad = []
    for p in rtl:
        text = p.read_text(encoding="utf-8")
        licences = SPDX.findall(text)
        if licences != ["MIT"]:
            bad.append(f"{p.name}: SPDX licence lines {licences}, want ['MIT']")
        if APACHE in text.lower():
            bad.append(f"{p.name}: names an {APACHE.capitalize()} licence")
    assert not bad, (
        "rtl/ file with a licence header other than MIT only (REA-P2.35):\n  "
        + "\n  ".join(bad))
