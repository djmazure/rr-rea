# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
"""REA-P2.35 — the shipped tree names no third-party origin and no other licence.

Up to 1.15.4, rtl/rr_rea_jtag_intel.vhd said it was ported from another
project's Verilog TAP shim, under that project's Apache-2.0 licence. That
dependency was backed out (RTL-D.257) and 1.15.5 replaced the architecture
with one written from Intel's Virtual JTAG documentation. These tests keep the
attribution and the old code from coming back:

* no git-tracked file names that project, its package or its author, in
  its contents or in its path, except the repository-root changelog
  (``CHANGELOG`` or ``CHANGELOG.md``, exact path), whose contents may record
  history;
* every rtl/*.vhd carries exactly one SPDX licence expression, and that whole
  expression is ``MIT``, and names no Apache licence;
* the architecture of rr_rea_intel shares no code fragment or comment with
  the 1.15.4 architecture except the ones both must have (fingerprints
  below). A fragment is a VHDL token sequence (one declaration, one
  association element, one statement), so re-spacing, re-casing, re-indenting,
  joining or splitting lines, or deleting the comments does not hide a
  restored line.

The scan reads ``git ls-files`` at this repository's own top level, so it sees
exactly what a clone (and the registry upload) carries, and never an untracked
scratch file. The needles are assembled from fragments so this file does not
match itself.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
from collections.abc import Iterable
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

# The 1.15.4 revision and the path of its rr_rea_intel. The blob is read
# only through git, in memory, by the layout-restore test; it is never printed
# or written to the tree.
OLD_REV = "ff10063d11170ef2837e3ed77ee5d3a3c2d20420"
OLD_INTEL_PATH = "rtl/rr_rea_jtag_intel.vhd"

# SHA-256 (first 16 hex digits) of each normalised fragment of the 1.15.4
# rr_rea_intel architecture (blob 9ee61ab5, commit ff10063d) that the 1.15.5
# architecture does not share. The fragments the two share are the ones any
# wrapper must have: Intel's component port names, the rr_rea_top port and
# generic names mapped one to one, keywords. Storing digests, not text, keeps
# the old lines out of the tree. Normalisation: see _fragments.
OLD_ARCH_FINGERPRINTS = frozenset({
    "0017561fccc29746", "12ba0eb561f6c5bb", "18e9a83e59a419bf",
    "19a28b97951c69d9", "1c3faec18564d255", "2614bcf3ba05b1b2",
    "266972d4f0f99285", "3c4f7f13764a8660", "3dfe9dff23781728",
    "41be921c49ef3a8a", "4d013f7bf6faa3ec", "4e2989eed28270dc",
    "4f72601d8f77ad1e", "622fcce2dc3f54c4", "784ecc970fed1c1f",
    "79acf65fdf6de69a", "7dff275bf3813a73", "7e4dda78d943f8c7",
    "7f647baf1d5705cc", "83d79aa0e93e5a56", "92bd39d56a60afcd",
    "92f05269a740c601", "a0bc4194a767ef74", "aedfe7fece9a09c8",
    "af54690d82379aa3", "b844f67cb97a931b", "c0caf369b6eccf4f",
    "c1f926e54302adc6", "c7108e42be936140", "caf938ae3f711207",
    "d022792b2960d0b2", "d3b08d668b307a4e", "d9e361096b875bb3",
    "e1c3b81e1b3b3615", "e930e0568c7e014a", "e9cb80af6d69880c",
    "ea8a93f3d2fd3020", "f0800e01cb0f5c94",
})

# VHDL lexical elements, in match order. Whitespace is never a token, so no
# spacing, indentation or line break reaches a fragment.
_TOKEN = re.compile(
    r"(?P<comment>--[^\n]*)"
    r"|(?P<string>\"(?:[^\"\n]|\"\")*\")"
    r"|(?P<char>'.')"
    r"|(?P<word>\\[^\\\n]*\\|\w+(?:#[\w.:]*#)?)"
    r"|(?P<delim>=>|<=|:=|/=|>=|\*\*|<>|[^\s\w])"
)
# A fragment ends after these tokens ...
_END_AFTER = frozenset({";", ",", "is", "begin"})
# ... and before these keywords, so a declaration, an association element and
# a statement are each one fragment.
_END_BEFORE = frozenset({
    "alias", "attribute", "begin", "component", "constant", "end",
    "function", "generic", "port", "procedure", "process", "shared",
    "signal", "subtype", "type", "variable",
})
# An opening parenthesis right after one of these opens a list; the list's
# elements are fragments of their own.
_LIST_OPENERS = frozenset({"map", "generic", "port"})
# Punctuation trimmed off both ends of a fragment before it is hashed, so the
# last element of a list ("x => y);") and any other ("x => y,") hash alike.
_TRIM = frozenset({"(", ")", ",", ";"})


def _tokens(vhdl: str) -> list[tuple[str, str, int, int]]:
    """(kind, lower-cased text, start, end) of every lexical element."""
    return [
        (m.lastgroup, m.group(0).lower(), m.start(), m.end())
        for m in _TOKEN.finditer(vhdl)
    ]


def _arch_span(vhdl: str) -> tuple[int, int]:
    """Character span of 'architecture <a> of rr_rea_intel ... end ...;'."""
    toks = _tokens(vhdl)
    code = [t for t in toks if t[0] != "comment"]
    for i in range(len(code) - 3):
        if (code[i][1] == "architecture" and code[i + 2][1] == "of"
                and code[i + 3][1] == "rr_rea_intel"):
            name = code[i + 1][1]
            for j in range(i + 4, len(code) - 1):
                if code[j][1] == "end" and code[j + 1][1] in (
                        "architecture", name):
                    k = j
                    while k < len(code) and code[k][1] != ";":
                        k += 1
                    assert k < len(code), "architecture end has no ';'"
                    return code[i][2], code[k][3]
    raise AssertionError(
        "no 'architecture ... of rr_rea_intel ... end architecture' block "
        "found")


def _digest(norm: str) -> str:
    return hashlib.sha256(norm.encode()).hexdigest()[:16]


def _pretty(words: list[str]) -> str:
    text = " ".join(words)
    text = re.sub(r" ([;,)])", r"\1", text)
    text = re.sub(r"\( ", "(", text)
    return re.sub(r" ?\. ?", ".", text)


def _fragments(vhdl: str) -> dict[str, str]:
    """digest -> fragment for the rr_rea_intel architecture in *vhdl*.

    The architecture is lexed into VHDL tokens, lower-cased. Each comment is
    one fragment: its words, single-spaced. The code tokens are cut into
    fragments at ';' and ',', after 'is' and 'begin', before each declaration
    keyword, 'begin', 'end', 'generic' and 'port', and after the '(' that
    opens a generic, port or map list. The digest is taken over the tokens of
    the fragment, single-spaced, with list punctuation trimmed off both ends.
    So re-indenting, re-aligning, re-spacing around '=>' or ';', re-casing,
    joining or splitting lines and deleting comments leave every remaining
    fragment's digest as it was.
    """
    a, b = _arch_span(vhdl)
    out: dict[str, str] = {}

    def flush(words: list[str]) -> None:
        core = list(words)
        while core and core[0] in _TRIM:
            core.pop(0)
        while core and core[-1] in _TRIM:
            core.pop()
        if core:
            out[_digest(" ".join(core))] = _pretty(words)
        words.clear()

    cur: list[str] = []
    prev = ""
    for kind, text, _, _ in _tokens(vhdl[a:b]):
        if kind == "comment":
            norm = " ".join(re.findall(r"\w+", text[2:]))
            if norm:
                out[_digest(norm)] = norm
            continue
        if text in _END_BEFORE:
            flush(cur)
        cur.append(text)
        if text in _END_AFTER or (text == "(" and prev in _LIST_OPENERS):
            flush(cur)
        prev = text
    flush(cur)
    return out


def _strip_comments(vhdl: str) -> str:
    """*vhdl* with every comment token blanked out, code left in place."""
    out, pos = [], 0
    for kind, _, a, b in _tokens(vhdl):
        if kind == "comment":
            out.append(vhdl[pos:a])
            pos = b
    out.append(vhdl[pos:])
    return "".join(out)


def _tracked_entries() -> list[tuple[str, bytes | None]]:
    """(path, contents) of every git-tracked path; contents None if the path
    is not a regular file in the working tree (a gitlink, a deleted file)."""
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
    entries: list[tuple[str, bytes | None]] = []
    for raw in out.split(b"\0"):
        if not raw:
            continue
        rel = raw.decode("utf-8", errors="replace")
        f = REPO / rel
        entries.append((rel, f.read_bytes() if f.is_file() else None))
    return entries


def _attribution_hits(
        entries: Iterable[tuple[str, bytes | None]]) -> list[str]:
    """Every needle in a tracked path, and in the contents of every tracked
    file except the root changelog (exact path)."""
    hits = []
    for rel, data in entries:
        for needle in NEEDLES:
            if needle in rel.lower():
                hits.append(f"{rel}: path names {needle}")
        if data is None or rel in CHANGELOG_PATHS:
            continue
        text = data.decode("utf-8", errors="replace").lower()
        for lineno, line in enumerate(text.splitlines(), 1):
            for needle in NEEDLES:
                if needle in line:
                    hits.append(f"{rel}:{lineno}: {needle}")
    return hits


def _old_intel() -> str:
    r = subprocess.run(
        ["git", "cat-file", "blob", f"{OLD_REV}:{OLD_INTEL_PATH}"],
        cwd=REPO, capture_output=True,
    )
    assert r.returncode == 0, (
        f"the 1.15.4 revision {OLD_REV[:8]} is not in this clone's history, "
        "so the reuse guard cannot be checked against it; fetch the full "
        "history (git fetch --unshallow)")
    return r.stdout.decode("utf-8", errors="replace")


def test_no_third_party_attribution_outside_changelog():
    entries = _tracked_entries()
    rels = {rel for rel, _ in entries}
    # Anti-vacuity: the scan must see the file the attribution lived in.
    assert "rtl/rr_rea_jtag_intel.vhd" in rels, sorted(rels)[:20]
    assert len(entries) > 50, f"only {len(entries)} tracked files seen"

    hits = _attribution_hits(entries)
    assert not hits, (
        "third-party attribution found outside CHANGELOG (REA-P2.35):\n  "
        + "\n  ".join(hits))


def test_attribution_scan_reads_file_paths():
    # A tracked file whose PATH names the third party, with harmless contents,
    # is as much in the shipped tree as one whose text does.
    missed = []
    for needle in NEEDLES:
        for rel in (f"doc/{needle}-notes.md",
                    f"doc/{needle.upper()}/README.md",
                    f"rtl/rr_rea_{needle.capitalize()}_shim.vhd"):
            if not _attribution_hits([(rel, b"harmless notes\n")]):
                missed.append(rel)
            # A gitlink or a deleted file has a path but no contents.
            if not _attribution_hits([(rel, None)]):
                missed.append(f"{rel} (no contents)")
    assert not missed, (
        "tracked path naming the third party not reported (REA-P2.35):\n  "
        + "\n  ".join(missed))


def test_changelog_exemption_is_the_exact_root_path():
    attribution = f"ported from {NEEDLES[0]} by {NEEDLES[2]}\n".encode()
    # Only CHANGELOG and CHANGELOG.md at the repository root may record it.
    exempted = [
        rel for rel in ("doc/CHANGELOG_vendor_notes.md",
                        "CHANGELOG_vendor_notes.md",
                        "CHANGELOG.md.orig",
                        "docs/CHANGELOG.md",
                        "rtl/CHANGELOG",
                        "changelog.md")
        if not _attribution_hits([(rel, attribution)])
    ]
    assert not exempted, (
        "attribution exempted like the root changelog (REA-P2.35):\n  "
        + "\n  ".join(exempted))
    # And the root changelog itself is still allowed to record the history.
    for rel in sorted(CHANGELOG_PATHS):
        assert _attribution_hits([(rel, attribution)]) == [], rel


def test_reuse_guard_sees_through_a_layout_only_restore():
    old = _old_intel()
    a, b = _arch_span(old)
    old_arch = old[a:b]
    bare = _strip_comments(old_arch)
    want = set(_fragments(bare))
    # Anti-vacuity: the old architecture was found and has its real content.
    assert len(want) > 60, f"only {len(want)} fragments in the 1.15.4 code"

    # Layout-only rewrites of the 1.15.4 code: none changes a token.
    variants = {
        "comments stripped, no space around '=>' and ';'": re.sub(
            r"\s*;\s*", ";\n", re.sub(r"\s*=>\s*", "=>", bare)),
        "one line, upper case": " ".join(bare.split()).upper(),
        "one token per line, re-indented": "\n".join(
            "\t" * (i % 3) + t[1] for i, t in enumerate(_tokens(bare))),
        "spaces around every delimiter": re.sub(
            r"\s*(=>|:=|[;,():])\s*", r"  \1  ", bare),
    }
    changed = []
    for name, text in variants.items():
        got = set(_fragments(text))
        if got != want:
            changed.append(
                f"{name}: {len(want - got)} of {len(want)} fragment digests "
                "changed")
    assert not changed, (
        "a layout-only restore of the 1.15.4 architecture changes the "
        "fragments the reuse guard compares (REA-P2.35):\n  "
        + "\n  ".join(changed))

    # The guard, on the shipped file with its architecture replaced by each
    # restore, finds the old code: the code fingerprints were taken from that
    # blob with this normalisation.
    cur = INTEL.read_text(encoding="utf-8")
    ca, cb = _arch_span(cur)
    for name, text in variants.items():
        restored = cur[:ca] + text + cur[cb:]
        reused = set(_fragments(restored)) & OLD_ARCH_FINGERPRINTS
        assert len(reused) == 26, (
            f"the reuse guard passes a layout-only restore ({name}) of the "
            f"1.15.4 architecture: {len(reused)} of its 26 code fingerprints "
            "seen")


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

    # The comment fingerprints were taken from the 1.15.4 blob with this
    # comment normalisation: its comments (the architecture minus its bare
    # code) still yield all 12 of them.
    old = _old_intel()
    oa, ob = _arch_span(old)
    comments = (set(_fragments(old[oa:ob]))
                - set(_fragments(_strip_comments(old[oa:ob]))))
    assert len(comments & OLD_ARCH_FINGERPRINTS) == 12, (
        f"{len(comments & OLD_ARCH_FINGERPRINTS)} of the 12 comment "
        "fingerprints are fragments of the 1.15.4 architecture under this "
        "_fragments; retake them")
