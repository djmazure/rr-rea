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
* no tracked VHDL file that declares rr_rea_intel, or an architecture or a
  configuration of it, shares a code fragment or a comment with the 1.15.4
  architecture except the ones every wrapper must have (fingerprints below).
  The whole file is compared, so a second architecture, a configuration or a
  copy in another file is seen as well as the first architecture. A fragment
  is a VHDL token sequence (one declaration, one association element, one
  statement), so re-spacing, re-casing, re-indenting, joining or splitting
  lines, or deleting the comments does not hide a restored line.

The scan reads every path ``git ls-files`` lists at this repository's own top
level, so it sees exactly what a clone (and the registry upload) carries, and
never an untracked scratch file. It reads each path's blob in the index (for
a symbolic link that is its target, which git stores whether or not the
target exists) and, where it differs, the working-tree copy.

Two tests end by checking the fingerprints against the 1.15.4 revision
itself, which only a clone with history has. In a depth-limited clone that
last step is skipped, with the reason, after the history-free checks have
run: pinned digests of samples of our own, which move if the normalisation
the fingerprints were taken with moves. A clone that is not shallow and
lacks the revision fails. The needles are assembled from fragments so this
file does not match itself.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

#: The repository-local variables git exports to a hook it runs (GIT_DIR,
#: GIT_INDEX_FILE, ...), as `git rev-parse --local-env-vars` names them.
#: Inherited by a scratch `git init` or `git add`, they make it act on the
#: repository being pushed instead of the scratch one: in the pre-push gate
#: of 2026-12-05 a scratch `git init` here tried to rewrite the shared
#: checkout's .git/config. Every process this file starts runs without them.
_GIT_LOCAL_VARS = frozenset(subprocess.run(
    ["git", "rev-parse", "--local-env-vars"], cwd=REPO, capture_output=True,
    text=True, errors="replace", check=True).stdout.split())


def _env() -> dict[str, str]:
    """os.environ without git's repository-local variables."""
    return {k: v for k, v in os.environ.items() if k not in _GIT_LOCAL_VARS}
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
# only through git, in memory, by the last steps of
# test_reuse_guard_sees_through_a_layout_only_restore and
# test_fragment_normalisation_ignores_layout_only; it is never printed or
# written to the tree.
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
# A comment is a -- line comment or a VHDL-2008 /* ... */ block comment. A
# -- comment ends at any VHDL end of line: CR, LF, VT or FF (_LINE_ENDS).
# String literals and extended identifiers cannot hold one (GHDL rejects it),
# so their \n stop needs no widening.
_TOKEN = re.compile(
    r"(?P<comment>--[^\r\n\v\f]*|/\*(?s:.*?)\*/)"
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
    """digest -> fragment for every fragment of *vhdl*, all of it: every
    design unit, architecture and configuration in the text.

    The text is lexed into VHDL tokens, lower-cased. Each comment is one
    fragment: its words, single-spaced. The code tokens are cut into
    fragments at ';' and ',', after 'is' and 'begin', before each declaration
    keyword, 'begin', 'end', 'generic' and 'port', and after the '(' that
    opens a generic, port or map list. The digest is taken over the tokens of
    the fragment, single-spaced, with list punctuation trimmed off both ends.
    So re-indenting, re-aligning, re-spacing around '=>' or ';', re-casing,
    joining or splitting lines and deleting comments leave every remaining
    fragment's digest as it was.
    """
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
    for kind, text, _, _ in _tokens(vhdl):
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


# Longest run of comment words digested by _comment_runs. The longest 1.15.4
# comment fingerprint is 13 words; the cap only bounds the work per block.
_MAX_COMMENT_RUN = 64


def _comment_runs(vhdl: str) -> dict[str, str]:
    """digest -> words for every run of consecutive comment words in *vhdl*.

    A comment block is a sequence of comment tokens with no code token
    between them: adjacent comment lines, or a trailing comment and the
    comment lines after it. Its words are read in order across the lines,
    under the comment normalisation of _fragments, and every contiguous run
    of up to _MAX_COMMENT_RUN of them is digested. So a 1.15.4 comment
    rewrapped over several lines, or embedded in a longer comment, still
    yields that comment's digest, which _fragments (one digest per comment
    line) does not.
    """
    out: dict[str, str] = {}

    def flush(words: list[str]) -> None:
        for i in range(len(words)):
            for j in range(i + 1, min(len(words), i + _MAX_COMMENT_RUN) + 1):
                norm = " ".join(words[i:j])
                out[_digest(norm)] = norm
        words.clear()

    block: list[str] = []
    for kind, text, _, _ in _tokens(vhdl):
        if kind == "comment":
            block.extend(re.findall(r"\w+", text[2:]))
        else:
            flush(block)
    flush(block)
    return out


def _is_intel_source(vhdl: str) -> bool:
    """True if *vhdl* declares entity rr_rea_intel, or an architecture or a
    configuration of it."""
    code = [t[1] for t in _tokens(vhdl) if t[0] != "comment"]
    for i, w in enumerate(code):
        if w == "entity" and code[i + 1:i + 3] == ["rr_rea_intel", "is"]:
            return True
        if (w in ("architecture", "configuration")
                and code[i + 2:i + 4] == ["of", "rr_rea_intel"]):
            return True
    return False


def _reused_digests(entries: Iterable[tuple[str, bytes | None]],
                    fingerprints: frozenset[str] = OLD_ARCH_FINGERPRINTS,
                    ) -> dict[str, str]:
    """'path: digest: fragment' -> digest for every fingerprint found in a
    tracked VHDL file that declares or implements rr_rea_intel, the whole
    file read."""
    hits: dict[str, str] = {}
    for rel, data in entries:
        if data is None or not rel.lower().endswith((".vhd", ".vhdl")):
            continue
        text = data.decode("utf-8", errors="replace")
        if not _is_intel_source(text):
            continue
        frags = {**_comment_runs(text), **_fragments(text)}
        for d in frags.keys() & fingerprints:
            hits[f"{rel}: {d}: {frags[d]!r}"] = d
    return hits


def _reused(entries: Iterable[tuple[str, bytes | None]],
            fingerprints: frozenset[str] = OLD_ARCH_FINGERPRINTS) -> list[str]:
    return sorted(_reused_digests(entries, fingerprints))


def _strip_comments(vhdl: str) -> str:
    """*vhdl* with every comment token blanked out, code left in place."""
    out, pos = [], 0
    for kind, _, a, b in _tokens(vhdl):
        if kind == "comment":
            out.append(vhdl[pos:a])
            pos = b
    out.append(vhdl[pos:])
    return "".join(out)


def _git(repo: Path, *args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", *args], cwd=repo, input=data, env=_env(),
                          capture_output=True, check=True).stdout


def _tracked_entries(repo: Path = REPO) -> list[tuple[str, bytes | None]]:
    """(path, contents) for every git-tracked path of *repo*.

    Each path's blob in the index is one entry: for a symbolic link that is
    the link's target, stored whether or not the target exists. Where the
    working-tree copy differs (an unstaged edit), it is a second entry. A
    gitlink has no blob: its one entry has contents None."""
    top = _git(repo, "rev-parse", "--show-toplevel").decode().strip()
    assert Path(top).resolve() == repo.resolve(), (
        f"git top level is {top}, not this repo ({repo}); the scan would "
        "read another tree")
    staged = []
    for rec in _git(repo, "ls-files", "-s", "-z").split(b"\0"):
        if not rec:
            continue
        meta, raw = rec.split(b"\t", 1)
        mode, sha, _stage = meta.decode().split()
        staged.append((raw.decode("utf-8", errors="replace"), mode, sha))

    blob_shas = sorted({sha for _, mode, sha in staged if mode != "160000"})
    out = _git(repo, "cat-file", "--batch",
               data="".join(f"{sha}\n" for sha in blob_shas).encode())
    blobs: dict[str, bytes] = {}
    pos = 0
    for _ in blob_shas:
        nl = out.index(b"\n", pos)
        sha, kind, size = out[pos:nl].decode().split()
        assert kind == "blob", (sha, kind)
        blobs[sha] = out[nl + 1:nl + 1 + int(size)]
        pos = nl + 1 + int(size) + 1

    entries: list[tuple[str, bytes | None]] = []
    for rel, mode, sha in staged:
        if mode == "160000":
            entries.append((rel, None))
            continue
        blob = blobs[sha]
        entries.append((rel, blob))
        f = repo / rel
        if f.is_symlink():
            work = os.fsencode(os.readlink(f))
        elif f.is_file():
            work = f.read_bytes()
        else:
            continue
        if work != blob:
            entries.append((rel, work))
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
    return list(dict.fromkeys(hits))


SHALLOW_SKIP = "depth-limited clone"

# Set on every pytest that test_suite_passes_in_a_depth_one_clone starts.
# That test, and the tests below that start a pytest of their own, skip when
# it is set, so a nested run can never start another one.
NESTED_ENV = "REA_P2_35_NESTED"

# Set (to its session log) on the pytest that
# test_suite_terminates_under_a_parent_pytest_ini starts below a planted
# pytest.ini; inherited by everything that run starts.
PLANTED_ENV = "REA_P2_35_PLANTED_LOG"


def _skip_in_a_nested_run() -> None:
    """Skip a test that starts a pytest of its own when it is itself running
    in one: it already ran in the enclosing session."""
    for var in (NESTED_ENV, PLANTED_ENV):
        if os.environ.get(var):
            pytest.skip(f"{var} is set: this is a nested run, and the "
                        "enclosing session runs this test")


def _old_intel(what: str) -> str:
    """The 1.15.4 rr_rea_intel source, read from git history in memory.

    Skips the calling test (its history-free checks have already run) in a
    shallow clone, which does not have that revision; fails in a clone that
    is not shallow and still lacks it."""
    r = subprocess.run(
        ["git", "cat-file", "blob", f"{OLD_REV}:{OLD_INTEL_PATH}"],
        cwd=REPO, capture_output=True, env=_env(),
    )
    if r.returncode != 0:
        shallow = _git(REPO, "rev-parse", "--is-shallow-repository").strip()
        if shallow == b"true":
            pytest.skip(
                f"{SHALLOW_SKIP}: the 1.15.4 revision {OLD_REV[:8]} was not "
                f"fetched, so the check of {what} against it did not run; "
                "the history-free checks passed (git fetch --unshallow to "
                "run it)")
        raise AssertionError(
            f"the 1.15.4 revision {OLD_REV[:8]} is not in this clone's "
            "history although the clone is not shallow")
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


def _layout_variants(bare: str) -> dict[str, str]:
    """Layout-only rewrites of comment-free VHDL: none changes a token."""
    return {
        "comments stripped, no space around '=>' and ';'": re.sub(
            r"\s*;\s*", ";\n", re.sub(r"\s*=>\s*", "=>", bare)),
        "one line, upper case": " ".join(bare.split()).upper(),
        "one token per line, re-indented": "\n".join(
            "\t" * (i % 3) + t[1] for i, t in enumerate(_tokens(bare))),
        "spaces around every delimiter": re.sub(
            r"\s*(=>|:=|[;,():])\s*", r"  \1  ", bare),
    }


# Code of our own, written to exercise every cut and trim rule of
# _fragments, and the digest of each of its fragments under the code
# normalisation the 26 code fingerprints were taken with. A change to the
# lexer, the cut rules, the trim or the digest moves them; then the
# fingerprints must be retaken from the 1.15.4 blob (full history).
_CODE_SAMPLE = """\
ARCHITECTURE Probe OF rr_rea_intel IS
    constant C_W : natural := 16#1F#;
    signal  A_s, b_s : std_logic_vector(3 downto 0) := "01""1";
    component foo is port (x : in std_logic; y : out std_logic); end component;
BEGIN
    u : entity work.bar generic map (G_A => 1, G_B => '0')
        port map (p => a_s(0), q => open);
    c <= \\Ext Id\\ when x /= '1' else '0';
end;
"""
_CODE_PINNED = frozenset({
    "5f336885e7a6b97c", "af8b2503c74d065f", "e6f07d43b5c21db0",
    "8c00e4aa5e866d44", "f54e5659ef289993", "6985ca1f4daa5a58",
    "f3f09bd39086b672", "361e48d0308f20e3", "a5aebe40f79d635b",
    "028ff71cb4dd0817", "e546f9db3df42014", "2c7b62c9809b8ac7",
    "f8d397a33fcb9725", "05050b10b0aff477", "7204f688c126b53b",
    "493c18526361700d", "0b8337455b0b8d43", "318a317410159b23",
    "2bde1f6cc0174b58",
})


def test_reuse_guard_sees_through_a_layout_only_restore():
    # History-free, first: a layout-only rewrite of the shipped wrapper
    # leaves the fragment digests the reuse guard compares as they were.
    bare = _strip_comments(INTEL.read_text(encoding="utf-8"))
    want = set(_fragments(bare))
    # Anti-vacuity: the file was read and has its real content.
    assert len(want) > 60, f"only {len(want)} fragments in the shipped code"
    changed = []
    for name, text in _layout_variants(bare).items():
        got = set(_fragments(text))
        if got != want:
            changed.append(
                f"{name}: {len(want - got)} of {len(want)} fragment digests "
                "changed")
    # And the code normalisation is the one the fingerprints were taken
    # with: our sample's digests are the pinned ones.
    got = _fragments(_CODE_SAMPLE)
    moved = sorted(f"{got[d]!r}" for d in set(got) - _CODE_PINNED)
    if moved or set(got) != _CODE_PINNED:
        changed.append(
            "the code normalisation moved; retake the fingerprints: "
            + ", ".join(moved))
    assert not changed, (
        "a layout-only restore of the 1.15.4 architecture changes the "
        "fragments the reuse guard compares (REA-P2.35):\n  "
        + "\n  ".join(changed))

    # With history: the 26 code fingerprints are fragments of the 1.15.4
    # code, and the guard finds all 26 in the shipped file with its
    # architecture replaced by each layout-only rewrite of that code.
    old = _old_intel("the code fingerprints")
    a, b = _arch_span(old)
    old_bare = _strip_comments(old[a:b])
    code = set(_fragments(old_bare))
    assert len(code) > 60, f"only {len(code)} fragments in the 1.15.4 code"
    code_fps = code & OLD_ARCH_FINGERPRINTS
    assert len(code_fps) == 26, f"{len(code_fps)} of the 26 code fingerprints"
    cur = INTEL.read_text(encoding="utf-8")
    ca, cb = _arch_span(cur)
    weak = []
    for name, text in _layout_variants(old_bare).items():
        restored = cur[:ca] + text + cur[cb:]
        found = set(_reused_digests(
            [("rtl/rr_rea_jtag_intel.vhd", restored.encode())]).values())
        if not code_fps <= found:
            weak.append(f"{name}: {len(code_fps & found)} of 26")
    assert not weak, (
        "a layout-only restore of the 1.15.4 architecture changes the "
        "fragments the reuse guard compares (REA-P2.35):\n  "
        + "\n  ".join(weak))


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
    entries = _tracked_entries()
    intel = [(rel, data) for rel, data in entries
             if rel == "rtl/rr_rea_jtag_intel.vhd"]
    # Anti-vacuity: the wrapper is tracked, recognised as an rr_rea_intel
    # source, has its real content, and the fingerprint set is the full one
    # taken from the old architecture.
    assert intel, "rtl/rr_rea_jtag_intel.vhd is not tracked"
    text = intel[0][1].decode("utf-8")
    assert _is_intel_source(text)
    frags = _fragments(text)
    assert len(frags) > 60, f"only {len(frags)} fragments in the wrapper"
    assert "u_top : entity work.rr_rea_top" in frags.values()
    assert len(OLD_ARCH_FINGERPRINTS) == 38
    reused = _reused(entries)
    assert not reused, (
        "rr_rea_intel's architecture reuses lines of the 1.15.4 architecture "
        "it replaced (REA-P2.35):\n  " + "\n  ".join(reused))


# A probe declaration of our own stands for a restored line.
_PROBE = "signal legacy_probe_s : std_logic;"


def test_reuse_guard_reads_every_architecture_and_file():
    # The probe's digest under whatever normalisation _fragments has, so
    # this test checks only which text the guard reads.
    probe_fp = frozenset(_fragments(_PROBE))
    assert len(probe_fp) == 1, probe_fp
    cur = INTEL.read_text(encoding="utf-8")
    assert not _reused([("rtl/rr_rea_jtag_intel.vhd", cur.encode())],
                       probe_fp)
    arch = (f"architecture legacy of rr_rea_intel is\n    {_PROBE}\n"
            "begin\nend;\n")
    conf = ("configuration legacy_cfg of rr_rea_intel is\n"
            f"    for rtl\n    end for;\nend configuration;\n{_PROBE}\n")
    cases = {
        "a second architecture, after the first":
            [("rtl/rr_rea_jtag_intel.vhd", (cur + "\n" + arch).encode())],
        "a second architecture, before the first":
            [("rtl/rr_rea_jtag_intel.vhd",
              cur.replace("architecture rtl of rr_rea_intel",
                          arch + "\narchitecture rtl of rr_rea_intel",
                          1).encode())],
        "a second architecture in another file":
            [("rtl/rr_rea_jtag_intel.vhd", cur.encode()),
             ("rtl/rr_rea_intel_legacy.vhd",
              ("library ieee;\n" + arch).encode())],
        "a configuration of the entity in another file":
            [("sim/rr_rea_intel_cfg.vhdl", conf.encode())],
    }
    missed = [name for name, entries in cases.items()
              if not _reused(entries, probe_fp)]
    assert not missed, (
        "the reuse guard does not read every architecture of rr_rea_intel "
        "(REA-P2.35):\n  " + "\n  ".join(missed))
    # A file that neither declares nor implements rr_rea_intel is not read:
    # the other wrappers legitimately share rr_rea_top's port names.
    other = ("architecture rtl of rr_rea_xilinx7 is\n" + _PROBE
             + "\nbegin\nend;\n")
    assert not _reused([("rtl/rr_rea_jtag_xilinx7.vhd", other.encode())],
                       probe_fp)


# Comments of our own, and the digest of each under the comment
# normalisation the 12 comment fingerprints were taken with.
_COMMENT_SAMPLE = """\
-- Probe: Header, note!
--  Two   words--and_more 42
--
signal x_s : std_logic;  --trailing (note) here
"""
_COMMENT_PINNED = frozenset({
    "25063f10ed58ef22", "81b1f1f2f33281ea", "de9c29b046189b15",
})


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

    # The comment normalisation is the one the comment fingerprints were
    # taken with: our sample's comment digests are the pinned ones.
    sample = (set(_fragments(_COMMENT_SAMPLE))
              - set(_fragments(_strip_comments(_COMMENT_SAMPLE))))
    assert sample == _COMMENT_PINNED, (
        "the comment normalisation moved; retake the comment fingerprints: "
        f"{sorted(sample)}")

    # With history: the old architecture's comments yield all 12 comment
    # fingerprints.
    old = _old_intel("the comment fingerprints")
    oa, ob = _arch_span(old)
    comments = (set(_fragments(old[oa:ob]))
                - set(_fragments(_strip_comments(old[oa:ob]))))
    assert len(comments & OLD_ARCH_FINGERPRINTS) == 12, (
        f"{len(comments & OLD_ARCH_FINGERPRINTS)} of the 12 comment "
        "fingerprints are fragments of the 1.15.4 architecture under this "
        "_fragments; retake them")


def _run(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True,
                   env=_env())


def test_attribution_scan_reads_symlink_targets(tmp_path):
    # A symbolic link's target is stored in its blob, and ships whether or
    # not it resolves; a staged file deleted from the working tree still
    # ships too. The real git index of a scratch repository is read.
    repo = tmp_path / "repo"
    repo.mkdir()
    _run(repo, "init", "-q")
    (repo / "doc").mkdir()
    (repo / "doc" / "harmless.md").write_text("harmless notes\n")
    os.symlink(f"missing-{NEEDLES[0]}.md", repo / "doc" / "provenance.md")
    os.symlink(f"see {NEEDLES[2]}", repo / "doc" / "credit")
    (repo / "doc" / "gone.md").write_text(f"ported from {NEEDLES[1]}\n")
    _run(repo, "add", "-A")
    (repo / "doc" / "gone.md").unlink()
    entries = _tracked_entries(repo)
    rels = {rel for rel, _ in entries}
    assert rels == {"doc/harmless.md", "doc/provenance.md", "doc/credit",
                    "doc/gone.md"}, sorted(rels)
    hits = _attribution_hits(entries)
    missed = [rel for rel in ("doc/provenance.md", "doc/credit", "doc/gone.md")
              if not any(h.startswith(rel + ":") for h in hits)]
    assert not missed, (
        "tracked content not read by the attribution scan (REA-P2.35):\n  "
        + "\n  ".join(missed) + "\n  hits: " + repr(hits))
    # And an unstaged edit of a tracked file is read from the working tree.
    (repo / "doc" / "harmless.md").write_text(f"by {NEEDLES[3]}\n")
    assert any(h.startswith("doc/harmless.md:1:")
               for h in _attribution_hits(_tracked_entries(repo)))


def _copy_tracked_tree(dst: Path) -> None:
    """Put this tree's tracked files, as they are on disk, in the git
    repository ``dst`` and stage them."""
    for rel, data in _tracked_entries():
        if data is None:
            continue
        f = dst / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        if f.is_symlink() or f.exists():
            f.unlink()
        src = REPO / rel
        if src.is_symlink():
            os.symlink(os.readlink(src), f)
        elif src.is_file():
            shutil.copy2(src, f)
    _run(dst, "add", "-A")


def test_suite_passes_in_a_depth_one_clone(tmp_path):
    # A depth-limited clone (a CI checkout without fetch-depth: 0) lacks the
    # 1.15.4 revision. This file, on this tree's tracked files, must pass
    # there, with only the history test skipped and for that reason.
    if os.environ.get(NESTED_ENV):
        pytest.skip(f"{NESTED_ENV} is set: this is the nested run of an "
                    "enclosing depth-one test, which must not start another")
    dst = tmp_path / "shallow"
    dst.mkdir()
    _run(dst, "init", "-q")
    _run(dst, "fetch", "-q", "--depth=1", REPO.as_uri(), "HEAD")
    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"], cwd=dst, env=_env(),
        capture_output=True, text=True, check=True).stdout.strip()
    missing = subprocess.run(["git", "cat-file", "-e", OLD_REV], cwd=dst,
                             env=_env(), capture_output=True).returncode != 0
    # Anti-vacuity: the scratch repository really is what a CI checkout is.
    assert shallow == "true" and missing, (shallow, missing)

    _copy_tracked_tree(dst)

    me = Path(__file__).resolve().relative_to(REPO).as_posix()

    def outcomes(repo: Path, tag: str) -> dict[str, str]:
        junit = tmp_path / f"{tag}.xml"
        # No config file, and this checkout as rootdir and confcutdir: a
        # pytest.ini or conftest.py in a parent directory (a receipt
        # runner's, TIC-P2.642) would otherwise become the rootdir, and the
        # --deselect nodeid would stop matching. NESTED_ENV makes this test
        # skip in the child whatever the parent tree holds.
        env = {k: v for k, v in _env().items() if k != "PYTEST_ADDOPTS"}
        env.update({"PYTHONDONTWRITEBYTECODE": "1", NESTED_ENV: "1"})
        subprocess.run(
            [sys.executable, "-m", "pytest", me, "-q",
             "-c", os.devnull, f"--rootdir={repo}", f"--confcutdir={repo}",
             "-p", "no:cacheprovider",
             "--deselect", f"{me}::test_suite_passes_in_a_depth_one_clone",
             f"--junitxml={junit}"],
            cwd=repo, capture_output=True, text=True, env=env)
        out = {}
        for c in ET.parse(junit).iter("testcase"):
            if c.find("skipped") is not None:
                out[c.get("name")] = (
                    "skipped: " + c.find("skipped").get("message", ""))
            elif c.find("failure") is not None or c.find("error") is not None:
                out[c.get("name")] = "failed"
            else:
                out[c.get("name")] = "passed"
        return out

    full = outcomes(REPO, "full")
    shallow_run = outcomes(dst, "shallow")
    assert set(shallow_run) == set(full) and len(full) >= 10, (
        sorted(full), sorted(shallow_run))
    # A test may do in the shallow clone what it does with history, or skip
    # for the stated reason; it may not fail there instead.
    diverged = sorted(
        f"{n}: {full[n]} with history, {shallow_run[n]} at depth one"
        for n in full
        if shallow_run[n] != full[n]
        and not shallow_run[n].startswith(f"skipped: {SHALLOW_SKIP}"))
    assert not diverged, (
        "the provenance guards fail in a depth-one clone (REA-P2.35):\n  "
        + "\n  ".join(diverged))
    # Anti-vacuity: the depth-one run reached a history read and skipped it.
    assert any(o.startswith(f"skipped: {SHALLOW_SKIP}")
               for o in shallow_run.values()), shallow_run


def test_nested_run_does_not_start_another_depth_one_run(tmp_path,
                                                         monkeypatch):
    # The pytest that test_suite_passes_in_a_depth_one_clone starts carries
    # NESTED_ENV. If that test did not skip there, a child whose --deselect
    # missed it would start another child, and so on without end.
    _skip_in_a_nested_run()
    monkeypatch.setenv(NESTED_ENV, "1")
    reason = None
    try:
        test_suite_passes_in_a_depth_one_clone(tmp_path)
    except pytest.skip.Exception as e:
        reason = str(e)
    assert reason is not None and NESTED_ENV in reason, (
        f"with {NESTED_ENV} set, test_suite_passes_in_a_depth_one_clone "
        f"started a nested run instead of skipping (REA-P2.35): {reason!r}")


# What a tool that runs checkouts below a directory of its own (the receipt
# runner, TIC-P2.642) puts in that directory. This repository has no pytest
# configuration, so a bare pytest started in the checkout takes this
# pytest.ini as its config and the directory as its rootdir. The conftest
# logs every session that loads it, and stops a chain of them at depth 3.
_PLANTED_INI = "[pytest]\naddopts = -p no:cacheprovider\n"
_PLANTED_CONFTEST = f'''\
import os

import pytest


def pytest_configure(config):
    depth = int(os.environ.get("REA_P2_35_PLANTED_DEPTH", "0")) + 1
    os.environ["REA_P2_35_PLANTED_DEPTH"] = str(depth)
    with open(os.environ["{PLANTED_ENV}"], "a") as log:
        log.write(f"depth {{depth}} rootdir {{config.rootpath}}\\n")
    if depth >= 3:
        pytest.exit("planted conftest: nested pytest depth cap", returncode=7)
'''
PLANTED_BUDGET_S = 90

# Loaded through PYTEST_PLUGINS by every pytest the planted run starts, with
# or without a config file: logs each session's pid, cwd and config file.
_SESSION_PROBE = """\
import json
import os


def pytest_configure(config):
    with open(os.environ["REA_P2_35_PROBE_LOG"], "a") as log:
        log.write(json.dumps({"pid": os.getpid(), "cwd": os.getcwd(),
                              "inipath": str(config.inipath)}) + "\\n")
"""


def test_suite_terminates_under_a_parent_pytest_ini(tmp_path):
    # A copy of this repository, with its history, one directory below a
    # planted pytest.ini and conftest.py.
    _skip_in_a_nested_run()
    plant = tmp_path / "checkouts"
    copy = plant / "repo"
    plant.mkdir()
    (plant / "pytest.ini").write_text(_PLANTED_INI)
    (plant / "conftest.py").write_text(_PLANTED_CONFTEST)
    head = _git(REPO, "rev-parse", "HEAD").decode().strip()
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout",
                    str(REPO), str(copy)], check=True, capture_output=True,
                   env=_env())
    _run(copy, "checkout", "-q", "--detach", head)
    _copy_tracked_tree(copy)

    log = tmp_path / "planted.log"
    probe = tmp_path / "probe"
    probe.mkdir()
    (probe / "rea_p2_35_session_probe.py").write_text(_SESSION_PROBE)
    probe_log = tmp_path / "sessions.log"
    env = {k: v for k, v in _env().items()
           if k not in (NESTED_ENV, "PYTEST_ADDOPTS",
                        "REA_P2_35_PLANTED_DEPTH")}
    env.update({
        "PYTHONDONTWRITEBYTECODE": "1", PLANTED_ENV: str(log),
        "PYTEST_PLUGINS": "rea_p2_35_session_probe",
        "REA_P2_35_PROBE_LOG": str(probe_log),
        "PYTHONPATH": os.pathsep.join(
            [str(probe)] + ([os.environ["PYTHONPATH"]]
                            if os.environ.get("PYTHONPATH") else []))})
    me = Path(__file__).resolve().relative_to(REPO).as_posix()

    # Anti-vacuity: a bare pytest in the copy does take the planted
    # pytest.ini as its config and the planted directory as its rootdir.
    subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q",
                    me], cwd=copy, env=env, capture_output=True, timeout=60)
    bare = log.read_text().splitlines() if log.exists() else []
    assert bare == [f"depth 1 rootdir {plant}"], bare
    log.unlink()
    probe_log.unlink()

    # The depth-one test, run the way the receipt runner runs a selection:
    # its own rootdir and confcutdir, the planted pytest.ini above it.
    junit = tmp_path / "planted.xml"
    proc = subprocess.Popen(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         f"--rootdir={copy}", f"--confcutdir={copy}", "-o", "addopts=",
         f"--junitxml={junit}",
         f"{me}::test_suite_passes_in_a_depth_one_clone"],
        cwd=copy, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=PLANTED_BUDGET_S)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        out, _ = proc.communicate()
        raise AssertionError(
            f"the suite did not finish in {PLANTED_BUDGET_S} s below a "
            "planted pytest.ini (REA-P2.35); planted sessions:\n  "
            + (log.read_text() if log.exists() else "none")) from None
    sessions = [json.loads(line) for line in
                (probe_log.read_text().splitlines()
                 if probe_log.exists() else [])]
    # The run started here is the runner's own session, which does read the
    # planted pytest.ini (the runner passes no -c); only what it starts is
    # checked.
    nested = (log.read_text().splitlines() if log.exists() else []) + [
        f"pid {x['pid']} config {x['inipath']}" for x in sessions
        if x["inipath"] == str(plant / "pytest.ini") and x["pid"] != proc.pid]
    assert not nested, (
        "a nested pytest took the pytest.ini in the parent directory as its "
        "config (REA-P2.35):\n  " + "\n  ".join(nested))
    # Anti-vacuity: the depth-one test did start a nested pytest in the
    # copy, below the planted pytest.ini. Whether the depth-one test passes
    # is its own verdict, not this test's.
    started = [x for x in sessions
               if x["cwd"] == str(copy) and x["pid"] != proc.pid]
    assert started, (
        "no nested pytest started in the copy below the planted pytest.ini; "
        f"sessions: {sessions}\n" + out[-4000:])


# A comment of our own stands for a restored 1.15.4 comment.
_OWN_COMMENT = "probe comment of our own that spans several words"


def test_reuse_guard_sees_a_comment_rewrapped_over_lines():
    # History-free: the probe comment's digest under whatever normalisation
    # _fragments has, so this test checks only which comment text the guard
    # reads, not how a line is normalised.
    probe_fp = frozenset(_fragments(f"-- {_OWN_COMMENT}\n"))
    assert len(probe_fp) == 1, probe_fp
    cur = INTEL.read_text(encoding="utf-8")
    path = "rtl/rr_rea_jtag_intel.vhd"
    assert not _reused([(path, cur.encode())], probe_fp)
    ca, _ = _arch_span(cur)
    at = cur.index("\n", ca) + 1          # inside the architecture
    words = _OWN_COMMENT.split()
    cases = {
        "split over two comment lines":
            f"    -- {' '.join(words[:4])}\n    --   {' '.join(words[4:])}\n",
        "reflowed over three comment lines":
            f"-- {' '.join(words[:2])}\n-- {' '.join(words[2:6])}\n"
            f"--{' '.join(words[6:])}\n",
        "embedded in a longer comment":
            f"-- note: {_OWN_COMMENT}, kept for reference\n",
        "split across a trailing comment and the next line":
            f"    signal probe_s : std_logic;  -- {' '.join(words[:3])}\n"
            f"    -- {' '.join(words[3:])}\n",
    }
    missed = [name for name, text in cases.items()
              if not _reused([(path, (cur[:at] + text + cur[at:]).encode())],
                             probe_fp)]
    assert not missed, (
        "a comment rewrapped over lines hides it from the reuse guard "
        "(REA-P2.35):\n  " + "\n  ".join(missed))
    # Words separated by code are not one comment.
    apart = (f"    -- {' '.join(words[:4])}\n    signal probe_s : std_logic;\n"
             f"    -- {' '.join(words[4:])}\n")
    assert not _reused([(path, (cur[:at] + apart + cur[at:]).encode())],
                       probe_fp)

    # With history: each of the 12 1.15.4 comment fingerprints, its words
    # split over two adjacent comment lines in the shipped architecture, is
    # found. Only digests are reported; the old text is never printed.
    old = _old_intel("the rewrapped comment fingerprints")
    oa, ob = _arch_span(old)
    frags = _fragments(old[oa:ob])
    comment_fps = ((set(frags) - set(_fragments(_strip_comments(old[oa:ob]))))
                   & OLD_ARCH_FINGERPRINTS)
    assert len(comment_fps) == 12, f"{len(comment_fps)} of the 12"
    weak = []
    for d in sorted(comment_fps):
        w = frags[d].split()
        assert len(w) >= 2, d
        k = len(w) // 2
        text = f"-- {' '.join(w[:k])}\n-- {' '.join(w[k:])}\n"
        found = set(_reused_digests(
            [(path, (cur[:at] + text + cur[at:]).encode())]).values())
        if d not in found:
            weak.append(d)
    assert not weak, (
        "a comment rewrapped over lines hides it from the reuse guard "
        f"(REA-P2.35): {len(weak)} of 12 1.15.4 comment fingerprints "
        "missed: " + ", ".join(weak))


def test_reuse_guard_sees_a_comment_in_a_vhdl_2008_block_comment():
    # VHDL-2008 also has /* ... */ comments (GHDL accepts them under
    # --std=08). A 1.15.4 comment restored as one must be found like a --
    # comment (landing refusal of REA-P2.35 at 3a0dfaf).
    probe_fp = frozenset(_fragments(f"-- {_OWN_COMMENT}\n"))
    assert len(probe_fp) == 1, probe_fp
    cur = INTEL.read_text(encoding="utf-8")
    path = "rtl/rr_rea_jtag_intel.vhd"
    assert not _reused([(path, cur.encode())], probe_fp)
    ca, _ = _arch_span(cur)
    at = cur.index("\n", ca) + 1          # inside the architecture
    words = _OWN_COMMENT.split()
    cases = {
        "on one line": f"    /* {_OWN_COMMENT} */\n",
        "over two lines":
            f"    /* {' '.join(words[:4])}\n       {' '.join(words[4:])} */\n",
        "with a star on each continuation line":
            f"    /*\n     * {' '.join(words[:3])}\n     * {' '.join(words[3:])}\n     */\n",
        "after code on the same line":
            f"    signal probe_s : std_logic; /* {' '.join(words[:3])}\n"
            f"    {' '.join(words[3:])} */\n",
    }
    missed = [name for name, text in cases.items()
              if not _reused([(path, (cur[:at] + text + cur[at:]).encode())],
                             probe_fp)]
    assert not missed, (
        "a comment written as a VHDL-2008 block comment hides it from the "
        "reuse guard (REA-P2.35):\n  " + "\n  ".join(missed))
    # A block comment is a comment: blanked like a -- comment, so its words
    # never reach the code fragments.
    assert "probe" not in _strip_comments(f"/* {_OWN_COMMENT}\n probe */ x;")

    # With history: each of the 12 1.15.4 comment fingerprints, its words
    # split over a two-line block comment in the shipped architecture, is
    # found. Only digests are reported; the old text is never printed.
    old = _old_intel("the block-comment fingerprints")
    oa, ob = _arch_span(old)
    frags = _fragments(old[oa:ob])
    comment_fps = ((set(frags) - set(_fragments(_strip_comments(old[oa:ob]))))
                   & OLD_ARCH_FINGERPRINTS)
    assert len(comment_fps) == 12, f"{len(comment_fps)} of the 12"
    weak = []
    for d in sorted(comment_fps):
        w = frags[d].split()
        k = len(w) // 2
        text = f"/* {' '.join(w[:k])}\n   {' '.join(w[k:])} */\n"
        found = set(_reused_digests(
            [(path, (cur[:at] + text + cur[at:]).encode())]).values())
        if d not in found:
            weak.append(d)
    assert not weak, (
        "a comment written as a VHDL-2008 block comment hides it from the "
        f"reuse guard (REA-P2.35): {len(weak)} of 12 1.15.4 comment "
        "fingerprints")


#: Every VHDL-2008 end of line (LRM 15.3: a format effector other than
#: horizontal tabulation; CR LF is one end of line). Each ends a -- comment
#: for GHDL --std=08, so each must end one for the reuse guard.
_LINE_ENDS = {"LF": "\n", "CR": "\r", "CRLF": "\r\n", "VT": "\v", "FF": "\f"}


@pytest.mark.parametrize("end", sorted(_LINE_ENDS))
def test_every_vhdl_line_end_ends_a_comment_for_the_reuse_guard(end):
    sep = _LINE_ENDS[end]
    probe_fp = frozenset(_fragments(_PROBE))
    assert len(probe_fp) == 1, probe_fp
    cur = INTEL.read_text(encoding="utf-8")
    path = "rtl/rr_rea_jtag_intel.vhd"
    # Inside the architecture, found without the lexer under test, so a lexer
    # that mis-ends comments fails the assertion below, not this lookup.
    head = re.search(r"(?im)^[ \t]*architecture[ \t]+\w+[ \t]+of[ \t]+rr_rea_intel"
                     r"[ \t]+is\b[^\n]*\n", cur)
    assert head, "rr_rea_intel's architecture header not found"
    at = head.end()
    restored = f"    -- note{sep}    {_PROBE}\n"
    assert _reused([(path, (cur[:at] + restored + cur[at:]).encode())],
                   probe_fp), (
        f"code after a -- comment ended by {end} hides it from the reuse "
        "guard (REA-P2.35)")

    # With history: the whole 1.15.4 architecture, each line after a --
    # comment ended by this line end, still shows every code fingerprint.
    # Only digests are reported; the old text is never printed.
    old = _old_intel(f"the code fingerprints after a {end} comment end")
    oa, ob = _arch_span(old)
    code_fps = set(_fragments(_strip_comments(old[oa:ob]))) & OLD_ARCH_FINGERPRINTS
    assert code_fps, "no 1.15.4 code fingerprint to restore"
    text = "".join(f"-- note{sep}{line}\n" for line in old[oa:ob].split("\n"))
    found = set(_reused_digests(
        [(path, (cur[:at] + text + cur[at:]).encode())]).values())
    missed = sorted(code_fps - found)
    assert not missed, (
        f"code after a -- comment ended by {end} hides it from the reuse "
        f"guard (REA-P2.35): {len(missed)} of {len(code_fps)} 1.15.4 code "
        f"fingerprints, first {missed[:3]}")


def test_the_git_fixtures_leave_the_pushed_repository_alone(tmp_path):
    """Land refusal of REA-P2.35, 2026-12-05: the pre-push gate runs this
    file with git's hook variables set, and the scratch repositories of
    three tests then pointed at the repository being pushed. Run a scratch
    git fixture of this file under such variables, aimed at a decoy, and the
    decoy must come out byte-identical."""
    _skip_in_a_nested_run()
    decoy = tmp_path / "decoy"
    decoy.mkdir()
    clean = _env()
    for args in (["init", "-q"], ["-c", "user.name=d", "-c", "user.email=d@d",
                                  "commit", "-q", "--allow-empty", "-m", "d"]):
        subprocess.run(["git", *args], cwd=decoy, env=clean, check=True,
                       capture_output=True)
    (decoy / ".git" / "index").write_bytes(b"")
    hook_env = {**clean, "GIT_DIR": str(decoy / ".git"),
                "GIT_INDEX_FILE": str(decoy / ".git" / "index")}

    def state() -> dict[str, bytes]:
        git = decoy / ".git"
        return {p.relative_to(git).as_posix(): p.read_bytes()
                for p in sorted(git.rglob("*")) if p.is_file()}

    before = state()
    # Positive control: under these variables a dir-less git command does act
    # on the decoy, wherever it is run.
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    probe = subprocess.run(["git", "rev-parse", "--absolute-git-dir"],
                           cwd=elsewhere, env=hook_env, capture_output=True,
                           text=True, errors="replace", check=True)
    assert probe.stdout.strip() == str(decoy / ".git"), probe.stdout

    me = Path(__file__).resolve().relative_to(REPO).as_posix()
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-c", os.devnull,
         f"--rootdir={REPO}", f"--confcutdir={REPO}", "-p", "no:cacheprovider",
         f"{me}::test_attribution_scan_reads_symlink_targets"],
        cwd=REPO, env={**hook_env, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True, text=True, errors="replace", timeout=300)
    changed = sorted(k for k in set(before) | set(state())
                     if before.get(k) != state().get(k))
    assert not changed, (
        f"REA_P2_35_FIXTURE_WROTE_THE_PUSHED_REPO: {changed}\n{run.stdout[-2000:]}")
    assert run.returncode == 0 and "1 passed" in run.stdout, (
        f"rc {run.returncode}: {run.stdout[-2000:]}{run.stderr[-1000:]}")
