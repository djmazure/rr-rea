# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P2.35 — the shipped tree names no third-party origin and no other licence.

Up to 1.15.4, rtl/rr_rea_jtag_intel.vhd said it was ported from another
project's Verilog TAP shim, under that project's Apache-2.0 licence. That
dependency was backed out (RTL-D.257) and 1.15.5 replaced the architecture
with one written from Intel's Virtual JTAG documentation. These tests keep the
attribution and the old code from coming back:

* no git-tracked file names that project, its package or its author, except
  the repository-root changelog (``CHANGELOG`` or ``CHANGELOG.md``, exact
  path), which may record history;
* every rtl/*.vhd carries exactly one SPDX licence expression, and that whole
  expression is ``MIT``, and names no Apache licence;
* the architecture of rr_rea_intel shares no line with the 1.15.4
  architecture except the lines both must have (fingerprints below).

The scan reads ``git ls-files`` at this repository's own top level, so it sees
exactly what a clone (and the registry upload) carries, and never an untracked
scratch file. The needles are assembled from fragments so this file does not
match itself.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
INTEL = REPO / "rtl" / "rr_rea_jtag_intel.vhd"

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

# The only files allowed to record the history: the root changelog, by exact
# repository-relative path. A file elsewhere, or one whose name only starts
# with CHANGELOG, is scanned like any other.
CHANGELOG_PATHS = frozenset({"CHANGELOG", "CHANGELOG.md"})

# The whole SPDX expression to the end of the line, not its first token, so
# "MIT AND GPL-3.0-only" or "MIT OR Apache-2.0" is not read as "MIT".
SPDX = re.compile(r"SPDX-License-Identifier:[ \t]*(.*?)[ \t]*$", re.MULTILINE)

# SHA-256 (first 16 hex digits) of each normalised code or comment fragment of
# the 1.15.4 rr_rea_intel architecture (blob 9ee61ab5, commit ff10063d) that
# the 1.15.5 architecture does not share. The fragments the two share are the
# ones any wrapper must have: Intel's component port names, the rr_rea_top
# port and generic names mapped one to one, keywords. Storing digests, not
# text, keeps the old lines out of the tree. Normalisation: see _fragments.
OLD_ARCH_FINGERPRINTS = frozenset({
    "1f19a07984e09be7", "8a3f059afb935e9c", "8f44ebea1ad92e05",
    "0dfcd444fe6b1743", "132682eb693837ce", "1fc54d0174a75300",
    "54f90b2428a64a7e", "caf938ae3f711207", "203fe2083593e78d",
    "c5d2460a222b3331", "cead9342e44dc4b2", "18e9a83e59a419bf",
    "92bd39d56a60afcd", "e38502882f84ae1f", "51e389494d346b19",
    "2aa3cc2415d0e8b7", "e4a4e1f9e07c886c", "1cd307b181fdc083",
    "004f5bfc923270b2", "6e966e3bdeab86e8", "123e3f2abe90f997",
    "b7cd09b01f51f987", "c590e96b0454f097", "2614bcf3ba05b1b2",
    "faa03ee05d2d714d", "169820adebc0ffe4", "ca7dd134114746ed",
    "58a006ac60002ccf", "d3a51141799fdca2", "f556e5402b2a8e19",
    "8ebb6af25c21d30e", "42e0f0eca6092850", "89f4e8854f7a1075",
    "d4d8e4d1a9c95ba9", "b7cddb7fc649a360", "f56ca6b49efaace3",
    "295ea580ff5967e4", "16b174e24d5a55f1",
})

_ARCH = re.compile(
    r"^architecture\s+\w+\s+of\s+rr_rea_intel\b.*?^end\s+architecture",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)


def _fragments(vhdl: str) -> dict[str, str]:
    """digest -> fragment for the rr_rea_intel architecture in *vhdl*.

    Each line splits at the first ``--`` into a code part and a comment part;
    each non-empty part is lower-cased and its whitespace collapsed to single
    spaces, so re-indenting or re-aligning a line does not change its digest.
    """
    m = _ARCH.search(vhdl)
    assert m, "no 'architecture ... of rr_rea_intel' block found"
    out: dict[str, str] = {}
    for line in m.group(0).splitlines():
        code, _, comment = line.partition("--")
        for part in (code, comment):
            norm = " ".join(part.lower().split())
            if norm:
                out[hashlib.sha256(norm.encode()).hexdigest()[:16]] = norm
    return out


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
        rel = f.relative_to(REPO).as_posix()
        if rel in CHANGELOG_PATHS:
            continue
        text = f.read_bytes().decode("utf-8", errors="replace").lower()
        for lineno, line in enumerate(text.splitlines(), 1):
            for needle in NEEDLES:
                if needle in line:
                    hits.append(f"{rel}:{lineno}: {needle}")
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


def test_spdx_check_reads_the_whole_expression():
    # The regex itself, on the compound expressions the check must refuse.
    assert SPDX.findall("-- SPDX-License-Identifier: MIT\n") == ["MIT"]
    assert SPDX.findall(
        "-- SPDX-License-Identifier: MIT AND GPL-3.0-only  \n") == [
        "MIT AND GPL-3.0-only"]
    assert SPDX.findall(
        "-- SPDX-License-Identifier:MIT OR Apache-2.0") == ["MIT OR Apache-2.0"]


def test_intel_architecture_shares_no_line_with_the_1_15_4_one():
    frags = _fragments(INTEL.read_text(encoding="utf-8"))
    # Anti-vacuity: the block was found and has its real content, and the
    # fingerprint set is the full one taken from the old architecture.
    assert len(frags) > 60, f"only {len(frags)} fragments in the architecture"
    assert "u_top : entity work.rr_rea_top" in frags.values()
    assert len(OLD_ARCH_FINGERPRINTS) == 38
    reused = sorted(
        f"{d}: {frags[d]!r}" for d in frags.keys() & OLD_ARCH_FINGERPRINTS)
    assert not reused, (
        "rr_rea_intel's architecture reuses lines of the 1.15.4 architecture "
        "it replaced (REA-P2.35):\n  " + "\n  ".join(reused))


def test_fragment_normalisation_ignores_layout_only():
    a = ("architecture rtl of rr_rea_intel is\n"
         "    signal  Foo_s : std_logic;   -- A  Note\n"
         "end architecture;\n")
    b = ("ARCHITECTURE rtl OF rr_rea_intel IS\n"
         "signal foo_s : std_logic; --a note\n"
         "end architecture;\n")
    assert set(_fragments(a)) == set(_fragments(b))
    assert "signal foo_s : std_logic;" in _fragments(a).values()
    assert "a note" in _fragments(a).values()
