# AGENTS.md — rr_rea (RouteRTL Embedded Analyzer)

Repo-specific conventions for `rr-rea`, the first-party embedded logic-analyzer
IP. REA **graduated** from a routertl-vendored IP to a standalone registry IP
(`rr pkg add routertl/rea`) — this repo is its canonical home. It is developed
and **tested standalone**: tests resolve this repo's own `rtl/` (never a
vendored `ip/routertl/rea/` path — that fossil was removed 2026-07-23).

**There is no second tree to sync to any more (RTL-P2.989, 2026-08-05.)** The
SDK's byte-identical builtin under `routertl/ip/routertl/rea/`, `rea_sync.py`
and the byte-for-byte drift gate are all GONE — this repo is the sole source of
shipped REA RTL and the registry is the only distribution path. Anything that
still tells you to mirror a change into routertl is stale.

## What REA can do — capability summary for agents

Read this before planning a capture or an integration. Every line is backed by
`SPEC.md`; where a feature is limited or open, the ticket is named. (Checked
against this repo at `c2a63b3` and the RouteRTL SDK at `a9013711`,
2026-09-25.)

**Use it through the SDK.** `rr pkg add routertl/rea`, declare the instance in
`debug/<core>.yml` (probe list = the `probe_i` concatenation, LSB first), then
`rr ila identity` → `rr ila selftest` → `rr ila capture --core <name>`. Never a
vendor ILA / SignalTap in a RouteRTL project.

**Which FPGA families it is proven on** is `SPEC.md` "Per-family support
matrix" (REA-P3.9): a status, an evidence ticket, the version witnessed and
the open gaps for each family. Read it before promising REA on a part.
- **When a silicon witness lands** (REA-P2.14 first), update that row in SPEC
  and README in the same change, then refresh the "verified against" line.
  `tests/test_support_matrix_p3_9.py` keeps the two tables in agreement and
  refuses a silicon status that cites no evidence.
- A status only moves on a cited witness, never on a build or a sim.

| Feature | Enable | Notes |
|---|---|---|
| Single comparator: `==` `!=` `<` `>` rising falling on one masked field, or an all-`==` AND | always | `rr ila capture --trigger 'state == 3'`, `'rising(irq)'` |
| Mixed-op AND of up to `G_TRIG_CONDS` conditions | always | the host picks the array automatically; each condition value ≤ 32 bits |
| External board-pin trigger (OR / AND) | `ext_trigger_i` | on every vendor wrapper since 1.8.0 (REA-P3.6) |
| Cross-core trigger | `trigger_i` / `trigger_o` / `trigger_pulse_o` + `rr_rea_trig_xbar`, since ip 1.14.0 | freeze two clock domains together: A.`trigger_o` (toggle) → xbar → B.`trigger_i` (1-cycle pulse on B's clock), and the reverse; on one clock, `trigger_pulse_o` → `trigger_i` directly. A `trigger_i` fire does not signal `trigger_o`. On every wrapper. Before 1.14.0 `rr_rea_top` had no `trigger_i`, so the xbar reached no core (REA-P2.29) |
| Decimation | `DECIM` | `--decim N`: store 1 in N+1; windows count stored cells |
| Storage qualification | `G_QUAL_CONDS` 1..15 **and** `G_TIMESTAMP_W > 0` | store only when EQ/NE/RISE/FALL slots hold (AND/OR); `--qualify 'EXPR'`, `--qualify-any`, or `storage_qualifier:` in the yml |
| Timestamp plane | `G_TIMESTAMP_W` (default 32) | per-sample `sample_clk` count; exports of gapped captures are placed by it |
| `PRETRIG_VALID` | always | the host trims pre-trigger cells older than this capture |
| Force trigger (Vivado "Run Trigger Immediate") | always, `VERSION` >= `0x52454111` | `CTRL` bit[2] (`C_CTRL_BIT_FORCE_TRIG`): an armed core triggers on the sample present when the command lands, PRETRIG/POSTTRIG still frame it; `STATUS` bit[9] = forced; a no-op when idle, triggered or done; no `trigger_o` toggle (REA-P2.28) |
| Pretrigger hold-off | default ON, `VERSION` >= `0x52454115` (ip 1.16.0) | an armed core's trigger-condition matcher (pattern, edge, array, sequencer, ext pin) and `trigger_i` take no trigger until `PRETRIG` samples are stored since the arm; a condition in the fill is ignored; a `CTRL[2]` force and the `G_ARM_AT_RESET` boot event bypass it and trigger when they arrive, `PRETRIG_VALID` reporting the shorter window; `TRIG_MODE` bit[9] `no_holdoff` = 1 restores the old trigger-at-once behaviour (REA-P2.37); `rr ila` reporting a short capture is routertl work (RTL-P2.2693) |
| Boot-time reset-armed capture | `G_ARM_AT_RESET => true` + `G_RESET_*`, `VERSION` >= `0x52454113` | core leaves `sample_rst_i` ARMED (`STATUS[0]=1`, `STATUS[10]=1` `armed_at_reset`) with synthesis-time window/trigger/decim/qual config; captures a boot transition with zero host writes; selftest fill refused while waiting or holding the boot capture until a host `CTRL[1]` reset or `CTRL[0]` re-arm clears `STATUS[10]`; `CAPTURE_EPOCH` reads 1 for the boot capture; readable with AXI4-Lite reads only through `rr_rea_axi4lite`, also after the PS held `aresetn` through the boot (REA-REQ-979); since ip 1.15.2 a reset trigger that fires on every sample (EQ on an empty mask, which the all-zero `G_RESET_*` defaults are) fails elaboration (REA-REQ-980, REA-P2.33); `rr ila` has no descriptor key or no-re-arm read for it yet (routertl RTL-P2.2187), and `rr ila capture` re-arms and discards it (REA-P2.32) |
| Write-side SOURCE | `G_NUM_SOURCE` | JTAG-driven bits into the design, reset 0, no auto-release; `rr ila source` |
| Identity | always | `VERSION` magic, generic-derived `FEATURES`, source-hash `BUILD_ID` (build hook) |
| Readback integrity | always | CRC-32 of both planes + capture epoch; `rr ila selftest` |
| AXI4-Lite door | `G_REG_IFACE => "external"` + `rr_rea_axi4lite` | `--transport axi\|mmio`; the TAP is not instantiated |
| AXI-Stream window dump | `G_AXIS_WINDOW => true` | one consumer of the window at a time (REA-REQ-916) |
| Wide probes | `G_SAMPLE_W` up to 1024 | trigger and readback paged in 32-bit words |

**Sequencer (v0.15, REA-P3.7):** `G_TRIG_STAGES` 1..4 (default 0 = none) on
the top and every wrapper, SEQ window at 0x40, enabled by `TRIG_MODE` bit[1]. The RTL is wired;
`rr ila` cannot arm it until routertl RTL-P2.1400 lands.

**Force trigger (v0.17, REA-P2.28):** `FEATURES` has no free bit, so the
host gates CTRL[2] on `VERSION`. Arm, see `STATUS[0]` armed, then force: a
force that reaches the core before the arm is dropped, not held. The RTL is
wired; the host `REAClient.force_trigger()` lives in routertl and is not part
of this repo.

**Pretrigger hold-off (v0.21, REA-P2.37):** on by default, for the
trigger-condition matcher and `trigger_i` only. A force triggers when it
lands, also during the fill, and a boot event triggers the `G_ARM_AT_RESET`
capture whatever has been stored; in both cases compare `PRETRIG_VALID` with
`PRETRIG`. On an older core (VERSION < `0x52454115`) there is no hold-off and
bit[9] is ignored: compare `PRETRIG_VALID` with the `PRETRIG` you wrote.

**Not available:** segmented capture, `G_NUM_CHAN > 1`.

**Vendor wrappers.** `rr_rea_xilinx7` (BSCANE2, `G_CTRL_CHAIN` = USERn) and
`rr_rea_intel` (`sld_virtual_jtag`, `G_CTRL_CHAIN` = `sld_instance_index`),
and since 1.6.0 `rr_rea_jtag_microchip` (UJTAG, `G_CTRL_CHAIN` 1..4 = user
opcode 0x55..0x58, or a raw opcode 16..127). Since 1.8.0 all three pass
`G_TRIG_CONDS` (default 4) and `G_QUAL_CONDS` (default 0) to the core, and all
three have `ext_trigger_i` (REA-P3.6). Since 1.14.0 all three have
`trigger_i` and `trigger_pulse_o` (REA-P2.29). On PolarFire, instantiate it as
`entity rr_rea.rr_rea_jtag_microchip`: a `component` in your `work` library
does not bind to the package's `rr_rea` library under Libero.
Connect `trigger_o` (or `trigger_pulse_o`): with no observable output the
hierarchy can be pruned.

**Integration rules.** Clock REA from the observed boundary's own clock, and
reset it from a power-on reset the observed block cannot gate. On AMD the
package ships `constraints/rr_rea_scoped.xdc` (TCK clock plus
`set_max_delay -datapath_only` at half the faster period on every
synchronizer first stage), so the consumer adds no REA timing constraints.
With `rr_rea_xilinx7` it also ships `constraints/rr_rea_xilinx7_scoped.xdc`:
on 7-series it bounds the BSCANE2 outputs, and on UltraScale+, since 1.15.3,
it moves the TCK clock to BSCANE2 `INTERNAL_TCK`, without which the rr
no_clock gates refuse the build (REA-P2.34). Do not add your own clock on
BSCANE2 `TCK` or `tck_i`: on UltraScale+ it cuts that clock off again. On
Intel, since 1.7.0, `constraints/rr_rea_scoped.sdc` does the same
(`altera_reserved_tck` clock plus `set_net_delay` at half the faster period;
REA-P2.12). On Microchip, since 1.9.0, `constraints/rr_rea_scoped_microchip.sdc`
(UJTAG UDRCK clock plus a 5 ns `set_max_delay` and a hold waiver on every
first stage; REA-P2.13) ships under `sdc_per_vendor.microchip`, which needs an
rr with RTL-P2.1392. Never waive the crossings with
`set_clock_groups -asynchronous`. Write all configuration while disarmed, then
arm.

**Cost and speed (Vivado 2024.1, xc7z020-1, routed OOC, REA-P2.9/P2.11, 2026-09-26):**
8×1024 with no timestamps and 1 condition, 1038 LUT / 1553 FF / 0.5 BRAM
tile, 241 MHz; the defaults (12×4096, ts32, 4 conditions), 1586 / 2538 / 5.5,
214 MHz; 80×4096 with ts32, 5396 / 5561 / 13, 219 MHz, and 201 MHz with one
qualifier condition; 256×8192 with 8 trigger and 4 qualifier conditions,
36310 / 32033 / 72, 130 MHz. The full table and what limits each row are in
SPEC "Resources and Fmax per configuration".

**Open defects to design around** (check `tlog list --repo rr-rea` for their
current state):

- Window limit (REA-T2.6, fixed in v0.13 / ip 1.5.0): the TRIG_LATENCY
  (0xF4) samples stored while the trigger pipeline catches up land past the
  trigger cell whatever POSTTRIG says, so `PRETRIG + max(POSTTRIG,
  TRIG_LATENCY) >= DEPTH` is OVERFLOW and the host refuses it. The
  `rr ila capture` defaults are inside the limit.
- Qualifier builds store one cycle late (REA-P2.11, ip 1.5.1): with
  `G_QUAL_CONDS > 0` the capture FSM runs one sample cycle behind the probe
  so the qualifier can be a flop. Window, PRETRIG_VALID, pointers and
  timestamps are unchanged; writes, STATUS and trigger_out move one cycle.
  A cycle-exact testbench on such a build compares against the reference
  delayed one register (see `rr_rea_qual_lockstep_harness`'s `u_refd`), and
  ignores STATUS for one cycle after the arm.
- REA-T2.5: before ip 1.4.1, `PRETRIG_VALID` could vouch for 1-2 of those
  overwritten cells, and its since_arm - fire_lag chain capped Fmax at
  136-156 MHz on a -1 7-series.

## RTL / VHDL style

The existing RTL is the reference — match it. Salient conventions:

- **VHDL-2008**, one entity per file, a shared `rr_rea_pkg` package of types /
  constants / register addresses. SPDX header (`MIT`) on every file.
- `library ieee; use ieee.std_logic_1164.all; use ieee.numeric_std.all;` with
  the **indented-`use`** convention. `library work; use work.rr_rea_pkg.all;`.
- **Generics `G_`-prefixed** (`G_SAMPLE_W`, `G_DEPTH`, `G_TRIG_CONDS`).
  Internal constants `C_`-prefixed. Registered signals `_r`-suffixed.
- Every design unit's header comment cites its `requirements.yml` REQ IDs
  (`REA-REQ-N`). Contract-first: extend `requirements.yml` before the RTL.
- **Where a REQ goes (REA-P3.19).** A REQ observed at a sub-block's own ports,
  and tested only on that block or a harness of it, goes in that block's
  `requirements/<block>.yml`, which the root inherits. A REQ observed at
  `rr_rea_top` goes in `requirements.yml`. When a port or generic of
  `rr_rea_top` or of a block changes, update that contract's `port_contract`
  and `parameters` in the same change: `tests/test_contract_shape_p3_19.py`
  fails until you do. rr checks a block contract against the FIRST entity of
  its `hdl_file`, so a block with a contract has its own file
  (`rr_rea_pulse_xfer` left `rr_rea_cdc.vhd` for that reason, ip 1.15.5).
  The same test fails when a REQ in the root is tagged only by benches whose
  DUT is a block that has a contract.
- **Register addresses are single-sourced in `rea_regbank.yml`.** The
  `C_REGBANK_ADDR_*` constants in `rr_rea_pkg.vhd` live in a generated
  `REGBANK_ADDRESSES` marker block — regen via `rr regbank generate`, never
  hand-drift. Validate with `rr regbank validate rea_regbank.yml --strict`.

### Rising edge only — no `falling_edge` unless completely justified (HARD RULE)

**Clock logic on the rising edge only.** Never introduce `falling_edge(clk)` or a
dual-edge design (some FFs rising, some falling) **unless it is completely
justified and documented inline** — a genuine, unavoidable protocol requirement,
not a convenience or a hold-margin trick.

Dual-edge clocking puts the clock's *duty cycle* into your timing budget,
doubles the STA edges to constrain, and maps poorly onto real fabric. When a
hold path is tight, **fix it with a timing constraint** (`set_clock_uncertainty`
hold pad, proper CDC, pipelining) — never by moving the source FF to the other
edge.

**The scar (REA-T1.1, 2026-07-23):** `rr_rea_jtag_iface` once registered TDO on
the **falling edge** of tck as an RTL-level hold-margin hack for the Arria-10
SLD-hub readback corruption (RTL-P1.96). It was dual-edge *and* it did not hold
up in silicon (REA readback stayed faulty). The corruption is an intra-tck
HOLD-slack problem; the proven fix is the SDC hold pad on the SLD domain, and the
RTL-correct readback is plain combinational `tdo <= sr(0)` — the vendor BSCAN /
`sld_virtual_jtag` primitive owns pin-level 1149.1 TDO timing. A legitimate
falling-edge use (rare) MUST carry an inline comment stating the unavoidable
reason and why no rising-edge/SDC alternative works.

## Linting

Pinned profile: **`esa-vhdl-strict-provisional`** (declared in `project.yml`
`linting.profile`). Run: `rr linting --profile esa-vhdl-strict-provisional
--src rtl`. New RTL (the v0.8 trust tier onward) is held strict from line one;
pre-existing findings on the shipped v0.7 RTL are a tracked triage backlog, not a
land-blocker — do not mass-rewrite field-proven RTL to satisfy the linter without
a ticket.

## The verification gate (REA-T2.3) — ARM IT ON EVERY CLONE

Because the drift gate is gone, nothing outside this repo verifies its RTL. The
gate is therefore ours, and it has three layers:

| Layer | What runs | Armed by |
|---|---|---|
| pre-push | `pytest tests/` + the full cocotb suite | `git config core.hooksPath .githooks` |
| CI | **nothing — the workflow is DISABLED** | `.github/workflows/ci.yml`, state `disabled_manually` on GitHub |
| publish | `rr pkg publish` refuses a red suite for `routertl/*` | routertl's `_prepublish_sim_gate` |

**`core.hooksPath` is LOCAL git config — it is not cloned.** A fresh clone has
NO pre-push gate until you run the command above, and the repo will look gated
when it isn't. Check with `git config core.hooksPath` before trusting it.

**GitHub CI does not run (measured 2026-09-26, REA-P2.15).** The `CI` workflow
is `disabled_manually`; its last run was a push on 2026-08-24 and it failed. A
push, PR or tag triggers nothing, so the pre-push hook and the publish gate are
the only automatic checks. Before it was disabled, its sim job was red on
RTL-T1.26: a published routertl wheel is Cython-compiled, and engine-script
dispatch resolved scripts by literal `.py` filename, so on a runner (no source
tree on the walk-up path) every dispatch missed: hooks skipped, EMPTY compile
order, `make: Nothing to be done for 'sim'`, all 39 tests red. It could not
reproduce on a dev bench. Re-enabling CI needs that fix in a released routertl
and a green run; until then do not describe a push as "CI-checked". **The
pre-push hook is the live behavioural gate**, and it is a real one: it runs on
the pushes that land this repo's work.

Why the whole suite and not a fast subset: it takes ~50 s, and a curated subset
silently stops covering every test file added after it was written.

**Scar (2026-08-06).** `C_REA_VERSION` was bumped `0x52454107` → `0x52454109`
and three test files kept the old literal. The suite sat RED for weeks because
nothing ran it. `tests/test_version_magic_single_source.py` is the cheap
structural backstop for that specific class; the gate above is the real fix.

## Releasing (REA-P2.15)

A version bump in `ip.yml` is not a release. Consumers resolve `routertl/rea`
by version (`^1.6.0`) through the registry, which knows only versions that were
TAGGED and PUBLISHED. On 2026-09-26 `ip.yml` had reached 1.8.0 through eleven
bumps while the newest tag was `v1.2.0`, so no consumer could resolve `^1.6.0`
(REA-P2.15, a recurrence of RTL-P2.1318). Every bump needs the steps below, or
a stated reason in its landing message why it is not released yet.

1. **Bump and land.** Bump `version:` in `ip.yml` with a changelog entry,
   through the gate, landed on `main` (in this bench's flow, via Mission
   Control).
2. **Tag the LAST commit of that version**: the newest commit on `main` whose
   `ip.yml` still says that version, i.e. the commit just before the next bump,
   or the tip if nothing has bumped since. `v1.2.0` is on `6350ce8`, the P2.5
   revision after the 1.2.0 bump, for that reason. Annotated tag, pushed with
   an SSH keepalive (so the ~15-min pre-push gate does not outlast the SSH
   idle window and die with `SIGPIPE`, `rc=141`, TIC-P2.694) and verified on
   the remote against the tag's exact ref and commit:
   `git tag -a vX.Y.Z <sha> -m "rr-rea X.Y.Z" && GIT_SSH_COMMAND='ssh -o ServerAliveInterval=15 -o ServerAliveCountMax=80' git push origin vX.Y.Z && test "$(git ls-remote --exit-code --tags origin refs/tags/vX.Y.Z refs/tags/vX.Y.Z^{} | awk '$2 == "refs/tags/vX.Y.Z^{}" {print $1}')" = "$(git rev-parse vX.Y.Z^{})"`.
3. **Publish from a clean checkout of that tag.** `rr pkg publish` records
   `git rev-parse HEAD` and uploads the working tree; it checks neither the tag
   nor a clean tree. So:
   `git -C <scratch> checkout --detach vX.Y.Z && git status --short` (must be
   empty), then `rr pkg publish -n routertl` from there. Its
   `_prepublish_sim_gate` runs the cocotb suite and REFUSES a red one for
   `routertl/*`; never pass `--skip-sim`.
4. **Verify** the registry row: version X.Y.Z with commit_sha equal to the
   tag's commit (`git rev-parse vX.Y.Z^{}`).

**A change to `rea_regbank.yml` also changes routertl (RTL-T3.282).** The host
address table `sdk/cli/rea/registers.py` lives in routertl, generated from this
map. routertl keeps a pinned copy of the map as test data
(`sdk/cli/tests/fixtures/rea/rea_regbank.pinned.yml`) and its nightly
pre-release sweep compares the register name/address pairs of that copy with
rr-rea at the revision in `scripts/ci/rr_rea_pin.env`. So a commit that adds,
moves or renames a register is not finished here: report it to Mission Control
so routertl refreshes the fixture, regenerates `registers.py` with
`rr regbank generate`, and bumps the pin to a tag that contains the change, all
in one routertl commit. Until then the sweep still compares against the older
pinned revision and cannot see the change.

**Tagging and publishing are the owner's call.** On this bench an agent does
not push tags or run `rr pkg publish`; it lands the bump and reports the
pending release to Mission Control. **Do not back-fill** tags for intermediate
versions nobody consumes just to silence a drift check (REA-P2.15 prohibits
it). Tag the versions a consumer actually needs, at the commit that is that
version.

## Simulation

- `rr sim run <test>` (ROUTERTL-001 sanctioned engine); every test ends with
  `engine.simulation.run_simulation(...)`. `rr sim run --all` for the suite.
- **Pass `--wait` from any script, hook or CI job** (RTL-T1.25). Under
  `RR_QUEUE_SIMS=1` a bare `rr sim run` SUBMITS to the queue and exits 0, so
  `if ! rr sim run X` reports a pass for a test that never ran. Measured: an
  `assert False` test exited 0 with the knob on and 1 with it off.
- Hard-coded expected values only (ROUTERTL-002) — never derive expectations
  from the DUT's own inputs at runtime.
- `rr sim coverage-map` enforces every `@requires(REA-REQ-N)` maps to a test.
- **Bug-finding-is-success**: a green adversarial run that finds nothing is a
  yellow flag. Never weaken an assertion or hack the BFM/DUT to make a test pass
  — diagnose first, file the defect (test-diagnosis-first).

## Formal

Trust-tier invariants carry `formal:` PSL blocks in `requirements.yml`
(`rr formal run --ip . --contract`). Every property is subject to the
**anti-vacuity gate** — prove it yields a COUNTEREXAMPLE when tightened before
trusting a PASS. A vacuous green on a trust feature is the exact failure this
tier exists to kill.
