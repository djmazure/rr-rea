# `rr_rea` — RouteRTL Embedded Analyzer (REA) Spec (register map v0.21)

## What it is
Architected vendor-neutral on-chip logic analyzer IP, JTAG-attached. Ships three vendor JTAG wrappers: Xilinx 7-series (`rr_rea_jtag_xilinx7`, BSCANE2-based), Intel/Altera (`rr_rea_jtag_intel`, `sld_virtual_jtag`-based) and Microchip PolarFire / PolarFire SoC (`rr_rea_jtag_microchip`, UJTAG-based, since 1.6.0) — selected per-vendor by `ip.yml` `synthesis.sources_per_vendor`. Agilex-family parts auto-route the host transport to QuartusStpJtagd (RTL-P3.747); Arria 10 / Stratix 10 / Cyclone V use the openocd vjtag transport. PolarFire parts use an OpenOCD bridge on the embedded FlashPro5 (RTL-P2.1279). **Frozen 49-bit DR JTAG register interface** at the on-chip layer; on the host side, routertl ships its own first-party client (`REAClient`) that uses the vendored transport for JTAG plumbing only. The seam is clear: routertl owns the capture protocol + register map; the vendored transport owns the JTAG transport layer.

## Per-family support matrix (REA-P3.9)

What has actually been witnessed on each FPGA family, as opposed to what the
wrappers are written for. Updated from the REA-P2.14 re-witness
(internal bench evidence, not shipped), with its tickets checked, on 2026-09-26.

Status values:

- **parity**: the reference platform; every feature is developed and witnessed here first.
- **works-with-gaps**: captures on silicon, with the named gaps open.
- **sim-only**: elaborates and simulates, with no silicon capture.
- **untested**: no build and no capture on record.
- **blocked**: reaches silicon, but the acceptance gate fails on the latest witness;
  do not trust a capture until the named gap closes.

A status changes only on a cited witness. **Re-verify this table whenever a
silicon witness lands** (the latest: REA-P2.16, the 1.10.0 sequencer, and
RTL-P2.1383, two cores on one UltraScale+ device).

<!-- rea-support-matrix:begin -->
| Family | Wrapper (JTAG path) | Status | Evidence | rr-rea witnessed | Open gaps |
|---|---|---|---|---|---|
| Xilinx 7-series | `rr_rea_jtag_xilinx7` (BSCANE2) | parity | RTL-P2.1097, REA-P2.14, REA-P2.16 | 1.9.0 | — |
| Xilinx UltraScale+ | `rr_rea_jtag_xilinx7` (BSCANE2) | parity | RTL-P2.1097, OPN-P2.20, REA-P2.14, RTL-P2.1383 | 1.9.0 | — |
| Intel Agilex 5 | `rr_rea_jtag_intel` (`sld_virtual_jtag`, System Console) | works-with-gaps | RTL-P2.1097, REA-P2.14 | 1.9.0 | RTL-P3.1528, RTL-P2.1407 |
| Intel Arria 10 | `rr_rea_jtag_intel` (`sld_virtual_jtag`, openocd or System Console) | blocked | RTL-P3.427, RTL-P1.96, RTL-P2.901 | 1.10.1 | RTL-P2.901, RTL-P3.1528, RTL-P3.1895 |
| Intel Cyclone V | `rr_rea_jtag_intel` (`sld_virtual_jtag`) | untested | — | — | — |
| Microchip PolarFire | `rr_rea_jtag_microchip` (UJTAG) | untested | — | — | — |
| Microchip PolarFire SoC | `rr_rea_jtag_microchip` (UJTAG); `rr_rea_axi4lite` (Linux MMIO) | works-with-gaps | DS-P2.132, DS-P2.128, REA-P2.14 | 1.9.0 | RTL-P2.1278 |
<!-- rea-support-matrix:end -->

**The four bench families are witnessed on rr-rea 1.9.0** (REA-P2.14,
2026-09-26). Each was built through `rr queue` from the demo pinned to
`0e30ea5`. Each passed the battery:
- canonical register readback: VERSION `0x5245410D`, BUILD_ID `0x903A93E9`; <!-- rea-magic:historical -->
- one trigger marker at the configured pretrigger index;
- a live, direction-checked (or counter-checked) window;
- a word-exact `rr ila selftest`.

That covers the REA-P2.10 CDC rework and the shipped constraints of
REA-P2.8/P2.12/P2.13 on silicon. **The 1.10.0 sequencer** was witnessed separately by
REA-P2.16 (2026-09-26) on a Zybo Classic (xc7z010), with `G_TRIG_STAGES=3` and rr-rea
1.10.0 (`42c5503`). All six checkpoints passed word-exact. The run was inside the SDH-P2.27
session (rr-sdh-toh `d3df271`). **Arria 10 on 1.10.1 is blocked** (field bench, 2026-10-01): the identity gate
fails, see the per-family notes below.

Per family:

- **Xilinx 7-series.**
  - REA-P2.14 ran on a Zybo Classic (xc7z010; the Z7-20 had no power that
    day): bit-sha MATCH, all checks passed.
  - RTL-P2.1097 (2026-08-04) had run the same battery at 0.8 on a Zybo Z7-20
    (xc7z020) and two Zybo Classics. That battery covers canonical register
    readback, readback integrity, a SOURCE → design → capture round trip, and
    4096 samples with exactly one trigger marker at pretrigger index 1024.
- **Xilinx UltraScale+.**
  - REA-P2.14 on a KV260 (xck26): bit-sha MATCH, all checks passed.
  - Earlier witnesses: RTL-P2.1097 at 0.8, and OPN-P2.20 (2026-09-25) at 1.3.0
    with storage qualification.
  - **Two cores on one device (RTL-P2.1383, 2026-09-28).** Before routertl
    `9f558a527`, a second core on USER2 read back the USER1 core. The host
    sent USER opcodes that xsdb decoded as the wrong instruction.
  - Routertl `9f558a527` sends the BSDL opcodes and `5c3b01e9b` calibrates
    the ZynqMP DR pad. With both, a KV260 image holding a 184-bit core on
    USER1 and an 80-bit core on USER2 passes `identity` and `selftest` on
    each, with default settings and each core's own CRC.
  - The fix is on the host side, so any rr-rea version benefits. The
    witness image pinned rr-rea `8143a30`, VERSION `0x5245410B`. <!-- rea-magic:historical -->
  - Details: routertl `docs/reference/REA_XILINX_JTAG.md`.
  - Plain UltraScale (non-plus) has no witness. Its USER opcodes come from
    the xcku040 BSDL and have not been measured.
- **Intel Agilex 5.**
  - REA-P2.14 on a DE25-Standard, built on routertl `ed08f52a`. It passes
    signoff with `altera_reserved_tck` constrained at 30 MHz (CLOCK0_50
    +16.346 ns, tck +11.960 ns). That is the first capture on a constrained
    Altera build: RTL-P2.1395 applied the demo SDC, and RTL-P2.1404 stopped it
    timing the SDM JTAG pins as board I/O.
  - Gap RTL-P3.1528: there is no bitstream-identity readback on Altera, so the
    witnessed image is UNCONFIRMED. The evidence records the `.sof` sha256
    instead.
  - Gap RTL-P2.1407: `rr` resolves Quartus from PATH, not the project's Pro
    `tool_path`. On a bench whose PATH carries Quartus Std, the DE25's
    USB-Blaster III is then "not detected"; the witness ran with the Pro bin
    first on PATH.
  - Device limit (REA-P3.11): Quartus builds each capture plane as two M20K
    copies. Agilex 5 has no dual-clock true-dual-port RAM mode, so no coding
    avoids it (measured; see the per-vendor cost section).
- **Intel Arria 10.**
  - Witnesses: first live Altera capture under RTL-P3.427 (2026-05-13), and
    the rea 0.7.2 hold-safe DR fix silicon-confirmed under RTL-P1.96. Both
    were unconstrained builds.
  - Timing: since routertl `ed08f52a` (RTL-P2.1404/RTL-P3.1838) the demo
    builds with its SDC applied and meets timing (clk_50 +14.830 ns). No
    capture has been taken on a constrained Arria 10 build.
  - **Blocked on rr-rea 1.10.1 (2026-10-01, field bench, RTL-P2.901).** Arria 10
    compiled with Quartus Std 23.1, 256-bit sample width, STA met including
    the core's own hold paths. The identity gate FAILS: control readback
    returns all-ones for every value with bit0=1 (VERSION `0x5245410F` and <!-- rea-magic:historical -->
    BUILD_ID read `0xFFFFFFFF`, FEATURES reads exact, and a read/write register
    holds odd values but reads them back as all-ones). Reproduced identically
    through the Std 23.1 and the Pro 26.1 System Console. The REAClient
    selftest fails and reports `unclassified` (RTL-P3.1895). Host: Windows JTAG server
    and USB-Blaster; Linux jtagd not yet tested. Not usable pending
    RTL-P2.901. The trust tier refused to capture, as designed.
  - Gap RTL-P2.901: wide readback chains on this family return corrupted
    values: Quartus Pro builds showed it in 2026-07 (whole-DR shift-left-1 at
    256 bits, bit0 all-ones at 704), and the Std 23.1 build above shows it
    too. **Accept every Arria 10 build with `rr ila selftest`** (and the
    odd-VERSION probe, REA-REQ-806) before trusting a capture.
  - Gap RTL-P3.1528, as for Agilex 5.
  - No Arria 10 board is on the routertl bench; the 1.10.1 witness is from a
    field bench.
- **Intel Cyclone V.** `rr_rea_jtag_intel` uses `sld_virtual_jtag`, which
  Cyclone V has, but no build or capture is on record and no board is on the
  bench.
- **Microchip PolarFire.** The UJTAG wrapper targets PolarFire as well as
  PolarFire SoC, but every Libero build and capture on record is on an MPFS
  (PolarFire SoC) part. Nothing has run on a plain PolarFire (MPF) device.
- **Microchip PolarFire SoC.** On the Discovery Kit (MPFS095T):
  - REA-P2.14 is the **first capture through the package-shipped
    `rr_rea_jtag_microchip`**. The wrapper Libero compiled is byte-identical to
    this repo's at `0e30ea5`. The counter profile passed (4095/4095 +1 steps,
    selftest word-exact). The programming job writes the fabric plus Libero's
    sNVM init clients, never eNVM; a fabric-only export is RTL-P3.1844.
  - Earlier witnesses, both with a copy of the wrapper kept outside the
    package: DS-P2.132 (2026-09-06), a UJTAG capture (VERSION `0x52454104`); <!-- rea-magic:historical -->
    and DS-P2.128 (2026-09-24), a Linux MMIO capture through `rr_rea_axi4lite`
    on FIC0 (VERSION `0x52454109`), rendered in RouteWave. <!-- rea-magic:historical -->
  - Gap RTL-P2.1278: `rr ila` cannot see the FlashPro5 while FPExpress holds
    it.

## Why first-party
- **Sliding-window from day one**: the dpram records continuously from reset deassertion. The naive approach gates the dpram write on `armed`, leaving uninit BRAM cells when the trigger fires before `pretrig_len` cycles have elapsed. We don't ship that bug.
- routertl-owned IP in the registry (`rr pkg add routertl/rea`).
- VHDL throughout, modular, contract-first per ROUTERTL conventions.

## Non-goals (v0.1)
- Trigger sequencer (multi-stage)
- Decimation
- External trigger input
- Segmented capture
- Storage qualification
- Edge-detect mode
- Multi-channel mux

These are parked on the version roadmap below.

---

## SW Interface Contract (frozen)

JTAG register map at the burst slave (32-bit words). v0.1 implements the registers below; everything else reads as 0.

The register bank is wholly synchronous or combinational: GHDL-to-Yosys
elaboration must infer no latches from disabled optional sequencer and qualifier
processes (REA-P2.24, REA-REQ-010).

| Offset | R/W | Name        | Notes |
|-------:|:---:|:------------|:------|
| `0x00` | RO  | VERSION     | Magic `0x52454115` ('REA' + v0.21 tier: the pretrigger hold-off and `TRIG_MODE` bit[9] `no_holdoff` (REA-P2.37), after v0.19 `G_ARM_AT_RESET` + `G_RESET_*` boot-time armed capture and `STATUS[10]` `armed_at_reset` (REA-P2.32), after v0.17 CTRL[2] force-trigger and STATUS[9] forced (REA-P2.28), the v0.15 multi-stage sequencer's SEQ window and FEATURES[30:28] depth (REA-P3.7), v0.13 TRIG_LATENCY (REA-T2.6) and v0.11 storage qualification; minor tracks features so the host refuses, not silently degrades). Tier byte is ODD by permanent contract. |
| `0x04` | WO  | CTRL        | bit[0]=arm_toggle, bit[1]=reset_toggle, bit[2]=force_trig_toggle (v0.17, REA-P2.28: an armed core triggers on the sample present when the command lands, also during the pretrigger fill: a force bypasses the hold-off, REA-P2.37; no-op when idle, triggered or done) |
| `0x08` | RO  | STATUS      | bit[0]=armed, [1]=triggered, [2]=done, [3]=overflow, [4]=crc_valid, [5]=selftest_busy, [6]=selftest_mode, [7]=selftest_refused, [8]=reserved 0 (host in-reset, RTL-P2.1377), [9]=forced (v0.17, REA-P2.28: this capture's trigger came from CTRL[2], not the pattern; cleared by arm and soft reset), [10]=armed_at_reset (v0.19, REA-P2.32: core came out of reset armed via `G_ARM_AT_RESET`; sticky across the boot capture until cleared by a host CTRL[0] arm or CTRL[1] soft reset) |
| `0x0C` | RO  | SAMPLE_W    | Synth-time generic |
| `0x10` | RO  | DEPTH       | Synth-time generic |
| `0x14` | RW  | PRETRIG     | Pretrigger sample count |
| `0x18` | RW  | POSTTRIG    | Posttrigger sample count |
| `0x1C` | RO  | CAPTURE_LEN | = PRETRIG + POSTTRIG + 1 (after `done`) |
| `0x20` | RW  | TRIG_MODE   | bit[0]=value_match; [1]=seq_en, [2]=array_en, [3]=ext_en, [7:4]=op, [8]=ext_and, [9]=no_holdoff (v0.21, REA-P2.37: 0, the reset value, = the trigger-condition matcher and `trigger_i` take no trigger before `PRETRIG` samples are stored since the arm; a `CTRL[2]` force and the `G_ARM_AT_RESET` boot capture bypass it; 1 = trigger as soon as armed, the pre-v0.21 behaviour) |
| `0x24` | RW  | TRIG_VALUE  | Comparator value — 32-bit window into word `TRIG_WORD_SEL` |
| `0x28` | RW  | TRIG_MASK   | Comparator bitmask — 32-bit window into word `TRIG_WORD_SEL` |
| `0x2C` | RW  | TRIG_WORD_SEL | Bank index for wide TRIG_VALUE/MASK (`G_SAMPLE_W>32`); resets to 0 (RTL-P2.658) |
| `0x30` | RW  | COND_SEL    | Comparator-array slot select (paged); resets to 0 (RTL-P3.647) |
| `0x34` | RW  | COND_CFG    | Slot `COND_SEL`: `{valid[31],lsb_hi[30:28],op[27:24],width[23:16],lsb_lo[15:8]}`; `field_lsb = (lsb_hi<<8)\|lsb_lo` is 11-bit (0..2047, RTL-P2.876/P3.647) |
| `0x38` | RW  | COND_VAL    | Slot `COND_SEL`: 32-bit compare value, right-aligned in the field (RTL-P3.647) |
| `0x3C` | RW  | SOURCE      | Write-side control bits INTO the design; low `G_NUM_SOURCE` bits → `source_out` (sample_clk). Resets to 0 = gated/safe (RTL-P2.837) |
| `0xA0` | RW  | CHAN_SEL    | Must be 0 in v0.1 |
| `0xA4` | RO  | NUM_CHAN    | = 1 in v0.1 |
| `0xB0` | RW  | DECIM       | Decimation ratio — store every (N+1)th sample (24-bit applied, bits [31:24] read 0, v0.3, REA-P2.23, REA-REQ-971) |
| `0xB4` | RW  | QUAL_MODE   | Storage qualification: bit[0]=enable, bit[1]=OR-combine (0=AND); resets to 0 = store every sample (REA-P2.7) |
| `0xB8` | RW  | QUAL_SEL    | Qualifier slot select (paged, 8-bit); resets to 0 |
| `0xBC` | RW  | QUAL_CFG    | Slot `QUAL_SEL`: the `COND_CFG` encoding; op EQ/NE/RISE/FALL only |
| `0xC0` | RW  | QUAL_VAL    | Slot `QUAL_SEL`: 32-bit value, right-aligned in the field |
| `0xC4` | RO  | TIMESTAMP_W | Exact `G_TIMESTAMP_W`; zero means no timestamp plane |
| `0xC8` | RO  | START_PTR   | Address of oldest sample after `done` |
| `0xCC` | RW  | DATA_WORD_SEL | Bank index for wide captured samples; resets to 0 (RTL-P1.91) |
| `0xD0` | RO  | FEATURES    | Generic-derived config fingerprint: `[7:0]`=G_TRIG_CONDS, `[15:8]`=G_NUM_SOURCE, `[16]`=wide-sample, `[17]`=wide-cond, `[18]`=timestamp plane (`G_TIMESTAMP_W>0`), `[19]`=readback integrity, `[20]`=`axi_stream_window` dump engine elaborated (reserved 0 until REA-P2.5), `[21]`=`udp_window` (Icebox, reserved 0), `[22]`=storage qualifier elaborated (`G_QUAL_CONDS>0`), `[23]`=reserved 0 for sample-domain liveness (the routertl host reads it, RTL-P2.1377; never set today), `[27:24]`=`G_QUAL_CONDS`, `[30:28]`=`G_TRIG_STAGES`, `[31]`=guarded 50-bit JTAG DR (`G_DR_GUARD` on a JTAG door, REA-P2.20; was `[23]` in 1.11.0, REA-P1.1) |
| `0xD4` | RO  | BUILD_ID    | 32-bit source/content hash (`C_REA_BUILD_ID`, build-generated pkg); 0 = not injected by the build flow (RTL-P3.1198/T2.119) |
| `0xD8` | RW  | DATA_PLANE_SEL | Capture read plane: 0=sample, 1=timestamp; resets to 0 |
| `0xDC` | RW  | SELFTEST_CTRL | bit[0]=fill_toggle; inverse writes request a readback selftest fill |
| `0xE0` | RW  | SELFTEST_SEED | LFSR seed sampled at fill acceptance; 0 selects `0x52454108` |
| `0xE4` | RO  | CRC_SAMPLE  | CRC-32 of the canonical sample-plane page stream; valid when STATUS[4] |
| `0xE8` | RO  | CRC_TS      | Independent CRC-32 of the timestamp-plane page stream; 0 without timestamps |
| `0xEC` | RO  | CAPTURE_EPOCH | Capture generation counter used as the anti-tear anchor |
| `0xF0` | RO  | PRETRIG_VALID | Pre-trigger cells of the window that belong to this capture (RTL-T1.16, REA-REQ-963) |
| `0xF4` | RO  | TRIG_LATENCY | Trigger-pipeline depth in samples, `ceil(G_SAMPLE_W/8) + ceil(log2(G_TRIG_CONDS))` (REA-T2.6, REA-REQ-964) |
| `0x0040` | RW | SEQ_BASE    | Sequencer window 0x40..0x9F (decodes nothing when `G_TRIG_STAGES = 0`, the default): stage K at `0x40 + 20*K` for K < `G_TRIG_STAGES` — +0 `SEQ_CFG` (count_target [15:0]), +4 `SEQ_VALUE`, +8 `SEQ_MASK` (both paged by `TRIG_WORD_SEL`), +0x0C/+0x10 reserved (REA-P3.7, REA-REQ-607) |
| `0x100`+ | RO | DATA_BASE  | DEPTH addresses; each returns word `DATA_WORD_SEL` from `DATA_PLANE_SEL` |

`VERSION` is the exact 32-bit protocol magic `0x52454115`. `CAPTURE_LEN`
updates directly from the configured registers as `PRETRIG + POSTTRIG + 1`
using 32-bit unsigned arithmetic; the host may read it before arm or done.
`TIMESTAMP_W` reports the exact synth-time generic. In v0.7 a nonzero value is
paired with `FEATURES[18]=1` and exposes the timestamp plane below. A v0.6 core
may report nonzero metadata without a plane; the host therefore reads timestamps
only from v0.7 or newer.

### Timestamp capture plane (RTL-T2.123)

When `G_TIMESTAMP_W > 0`, a modulo-`2**G_TIMESTAMP_W` free-running counter
increments on every `sample_clk`. The current counter value and sample are
written to their respective DPRAM planes using the exact same write-enable and
address, preserving one-to-one alignment across decimation gaps, trigger, and
ring wrap. `sample_rst` resets the counter; arm and the CTRL soft-reset pulse do
not, preserving time continuity between capture sessions.

Write 1 to `DATA_PLANE_SEL` and page timestamp words through `DATA_WORD_SEL` and
the existing `DATA_BASE` window. Write 0 to select samples. The host rotates both
planes by the same `START_PTR`, trims both to `CAPTURE_LEN`, and restores both
selectors to 0. `G_TIMESTAMP_W=0` elaborates no timestamp DPRAM, clears
`FEATURES[18]`, and plane 1 reads zero.

### Storage qualification (REA-P2.7)

A capture normally stores one sample per sample-clock cycle (or one per
`DECIM+1` cycles), so a 4096-deep window at 50 MHz covers 82 us. When the
events of interest are sparse (one bus write every 0.6 ms), almost the whole
window is idle cycles. Storage qualification stores a sample only on cycles
where a **qualifier** holds, so the window holds 4096 *events* spread over as
long as they take to happen.

- **Elaborated by `G_QUAL_CONDS`** (default 0: no qualifier logic, the core is
  byte-identical to v0.9). `G_QUAL_CONDS > 0` requires `G_TIMESTAMP_W > 0`
  (elaboration fails otherwise) — a qualified sample's index no longer says
  when it was taken, so the timestamp plane is how the host places it in time.
  `G_QUAL_CONDS <= 15`.
- **Slots** use the comparator-array encoding (`QUAL_SEL` pages `QUAL_CFG` /
  `QUAL_VAL`, exactly like `COND_SEL`/`COND_CFG`/`COND_VAL`). A slot compares a
  field of the probe: `EQ`/`NE` against its value, `RISE`/`FALL` when any bit of
  the field rose/fell since the previous sample-clock cycle. `LT`/`GT` are not
  available to the qualifier (it is a one-level equality/edge decision, so it
  carries no magnitude comparator); such a slot never qualifies, and the host
  refuses to program it.
- **One cycle of store latency** (REA-P2.11, 1.5.1). A core with
  `G_QUAL_CONDS > 0` decides the qualifier a cycle ahead into a flop, so its
  capture FSM runs one sample cycle behind the probe: every write, `STATUS`
  edge and `trigger_out` comes one cycle later than on a core without a
  qualifier. What the host reads does not change: the captured window,
  `PRETRIG_VALID`, `TRIG_PTR`/`START_PTR` and the timestamp plane (its counter
  starts one behind, so a cell still holds its sample's arrival cycle) are
  identical. `G_QUAL_CONDS = 0` builds are untouched.
- **`QUAL_MODE`**: `[0]` enables, `[1]` selects OR (any valid slot) instead of
  AND (every valid slot). Enabled with no valid slot stores every sample. The
  whole qualifier is arm-time configuration: it is latched on the arm pulse.
- **Windows count stored samples.** `PRETRIG` is the number of qualified samples
  kept before the trigger position, `POSTTRIG` the number stored after it, and
  decimation keeps every `(DECIM+1)`-th qualified sample.
- **Trigger position.** The trigger comparators see every cycle, qualified or
  not. When the triggering sample qualifies it is the trigger cell; when it does
  not, the trigger cell is the first sample stored after it. Its timestamp says
  where the window sits in time. `PRETRIG_VALID` is the exact count of qualified
  samples stored after the arm before the trigger position.
- **Discovery.** `FEATURES[22]=1` and `FEATURES[27:24]=G_QUAL_CONDS` on a core
  with a qualifier. A host SHALL NOT write the qualifier registers on a core
  whose `FEATURES[22]` reads 0 (they decode nowhere).

Typical use — every AXI-lite access to a slave whose probe carries a `do_wr`
bit at [0] and `do_rd` at [1]: one slot, `field_lsb=0`, `field_width=2`,
`op=NE`, `value=0`, `QUAL_MODE=1`.

### Wide trigger value/mask (`G_SAMPLE_W > 32`, RTL-P2.658)

The comparator covers the full `SAMPLE_W`, but the JTAG datapath is 32-bit, so
`TRIG_VALUE`/`TRIG_MASK` are banked into `⌈SAMPLE_W/32⌉` 32-bit words. To program
word *k*, write *k* to `TRIG_WORD_SEL` (0x2C) then write/read `TRIG_VALUE`/
`TRIG_MASK` — those addresses are a 32-bit window onto word *k*. `TRIG_WORD_SEL`
resets to 0, so a `SAMPLE_W≤32` core — or any host that never touches it — sees
the exact legacy single-word behaviour. The fail-fast elaboration ceiling is
`C_MAX_SAMPLE_W` = **1024 bits** (32 words) as of RTL-P2.876 (was 256); the
banked value/mask storage sizes to `⌈SAMPLE_W/32⌉` for the **instantiated**
width, not the ceiling. `TRIG_WORD_SEL` is 8-bit (256 words of headroom). The
host (`REAClient.configure`) pages trigger values automatically.

### Wide sample-width ceiling + un-ignorable guard (RTL-P2.876/P2.895)

`C_MAX_SAMPLE_W` is **1024**. A probe up to the ceiling (e.g. the field's
704-bit build) elaborates; the trigger value/mask page across `⌈SAMPLE_W/32⌉`
words (22 for 704) and capture readback pages `⌈SAMPLE_W/32⌉` words per cell.

**Wide datapath/config registers are validity-gated, not asynchronously
reset (RTL-P2.897).** `probe_pipe_r`, comparator values/masks, sequencer
values/masks, and the previous-sample register carry no observable state until
their resettable valid/enable controls are asserted. They therefore remain off
the `sample_rst` tree and load on normal sample clocks or atomically on arm.
This prevents reset-recovery fanout from scaling with `G_SAMPLE_W`; FSM state,
pipeline-valid bits, enables, pointers, and counters retain async assertion.

**Over-ceiling is a HARD elaboration error (RTL-P2.895).** A `G_SAMPLE_W >
C_MAX_SAMPLE_W` instantiation fails elaboration in **every** tool via a static
range violation (`constant C_CEILING_GUARD : natural range 0 to 0 :=
boolean'pos(G_SAMPLE_W > C_MAX_SAMPLE_W)` in `rr_rea_capture_fsm`). This exists
because the field shipped 704-bit silicon out of the old 256-bit contract: the
readable `assert … severity failure` is downgraded to a *warning* by vendor
synthesis (Quartus/Vivado), which then produced undefined silicon — the field
signature being that any register read whose value had bit0=1 returned
`0xFFFFFFFF`. The static-range bomb cannot be downgraded to a warning: the build
**halts**. (A `std_logic_vector(0 to N*2-2)` "negative range" bomb does **not**
work — `0 to -2` is a legal NULL range; the subtype-constraint form genuinely
fails.) The friendly assert stays for a readable message. Quartus/Vivado
enforcement is the on-hardware integrator-validation checkpoint (nvc is proven).

### Wide comparator conditions — `field_lsb ≥ 256` (RTL-P2.876)

The per-condition comparator field (`COND_CFG`) previously carried an 8-bit
`field_lsb`, reaching only bits 0..255. RTL-P2.876 extends it to **11 bits** by
adding `lsb_hi` in `COND_CFG[30:28]` (the previously-reserved gap):
`field_lsb = (lsb_hi << 8) | lsb_lo`, range 0..2047, so a condition field can sit
anywhere in a probe up to the ceiling. `field_width` stays 8-bit (a field is
≤255 bits; a wider full-width `==` uses the single-comparator `TRIG_VALUE`/`MASK`
path, RTL-P2.658b). `COND_CFG[7:0]` remains reserved (headroom for RTL-P2.881's
comparator redesign — this encoding does not consume it).

A core advertises the extended decode via `FEATURES[17]=wide_cond`, set exactly
when `G_SAMPLE_W > 256`. `REAClient` writes `lsb_hi` only when the core advertises
`wide_cond` and **refuses** a `field_lsb ≥ 256` on a core that doesn't (it would
decode only the low 8 bits and silently compare the WRONG bits) — plus it rejects
an un-encodable `field_width > 255` or `field_lsb > 2047`. A `field_lsb < 256`
leaves `lsb_hi = 0`, byte-identical to the legacy encoding (back-compat).

### Wide capture readback (`G_SAMPLE_W > 32`, RTL-P1.91)

Capture-data paging is independent of trigger-value paging. `DATA_WORD_SEL`
(0xCC) selects a 32-bit word, while `DATA_BASE + 4*i` continues to address
capture cell *i*. Word 0 contains bits [31:0], word 1 bits [63:32], and so on;
the final partial word is zero-padded. An out-of-range selector reads zero.
`DATA_WORD_SEL` resets to 0, preserving the historical low-word-per-cell view
for an older host and making `SAMPLE_W<=32` byte-identical to v0.4.

For a wide capture, `REAClient` writes each selector in ascending order, reads
the full cell window, merges words little-endian, masks to `SAMPLE_W`, and
restores the selector to 0. It refuses wide capture from a core older than v0.5
instead of silently repeating or truncating word 0.

**Sequencer fields (RTL-P3.691).** The multi-stage sequencer's per-stage
`SEQ_VALUE`/`SEQ_MASK` follow the same banking rule: a 32-bit window per field
paged by `TRIG_WORD_SEL`, `SEQ_STRIDE` unchanged, never a single 32-bit field
(which would reintroduce the cap P2.658b removed). See "Multi-stage trigger
sequencer (REA-P3.7)".

### Identity / content fingerprint (`FEATURES` 0xD0, `BUILD_ID` 0xD4, RTL-P3.1198)

`VERSION` (0x00) is a **hand-set magic** (`0x52454115` at the v0.21 tier). Its minor
byte is bumped by hand when the feature tier changes, so a diverged fork — even one
that dropped a fix or rewrote the capture FSM — copies the magic verbatim and reports
as canonical.
The magic cannot identify what is actually on silicon. Two RO registers close that
gap along the two axes a fork can diverge on:

- **`FEATURES` (0xD0)** is a **generic-derived** configuration fingerprint. Every
  field is a function of a synth-time generic (`[7:0]`=`G_TRIG_CONDS`,
  `[15:8]`=`G_NUM_SOURCE`, `[16]`=wide-sample when `G_SAMPLE_W > 32`,
  `[30:28]`=`G_TRIG_STAGES`, 0 when no sequencer, since v0.15), so a build
  compiled with a different configuration genuinely reports a different value — it
  cannot be forged by copying a constant. A host validates it against the
  configuration it expects (e.g. "I need 4 comparator slots; chip reports 4").
  This catches **configuration drift**.

- **`BUILD_ID` (0xD4)** is a 32-bit **source/content hash**. It catches **source
  drift** — the exact scenario that motivated the ticket (a ~600-line FSM fork
  reporting an identical `VERSION`) — by hashing the IP source so a fork with
  identical generics but a diverged implementation reports a different id.

  `rr_rea_regbank` reads `C_REA_BUILD_ID` from `rr_rea_build_id_pkg` **directly**
  (RTL-T2.119). The package is a **build-flow-GENERATED input — the IP ships no
  committed copy** (an earlier committed stub collided, same package name, with the
  consumer's generated copy; and a `std_logic_vector` generic didn't survive Vivado
  synthesis). A consuming project **regenerates** the package with the lower 32 bits
  of a SHA-256 over the REA source tree via the `rr_rea_build_id` **pre_build hook**
  (`sdk/scripts/rr_rea_build_id.py`) and lists its own generated copy — so the build
  only ever sees **one** `rr_rea_build_id_pkg`. Wire it in a consuming project:

  ```yaml
  sources:
    syn:
      - ../../ip/routertl/rea/rtl/rr_rea_pkg.vhd
      - generated/rr_rea_build_id_pkg.vhd      # generated per build (git-ignored)
      - ...                                    # (rest of the REA sources + your top)
  hooks:
    pre_build:
      - name: rr_rea_build_id
        script: routertl:sdk/scripts/rr_rea_build_id.py
        args: ["--ip-yml", "../../ip/routertl/rea/ip.yml",
               "--out", "generated/rr_rea_build_id_pkg.vhd"]
        watch: ["../../ip/routertl/rea/rtl/*.vhd"]
  ```

  Standalone IP sim/lint compile the 0-valued fixture
  `sim/cocotb/tests/rea/fixtures/rr_rea_build_id_stub.vhd`.

  `rr synth run` runs the hook first (git-ignore the `generated/` output). See
  `examples/zybo_rea_demo/` for the wired example. A host treats `0` as "unknown
  provenance" (no worse than the old magic-only trust); a non-zero value it compares
  against the released build's known id. **On-silicon** readback of a non-zero
  `BUILD_ID` is the field-validation checkpoint (the register + generic + hook are
  proven in sim: `test_rea_build_id_p3_1203.py` reads an injected id back over JTAG).

### Readback integrity (v0.8, REA-P2.1..3 — in progress)

The v0.8 trust tier adds an automatic CRC-32 sweep over the physical sample and
timestamp page streams after capture, serialized in the exact canonical order and
little-endian byte format read through `DATA_BASE`. `CRC_SAMPLE` and `CRC_TS` publish
atomically; `STATUS[4]` marks them valid. `CAPTURE_EPOCH` brackets host readback so
the pages and CRCs cannot silently come from different capture generations.
The selftest contract fills the sample plane with a deterministic seeded LFSR
pattern, then exercises the same sweep and production readback window; busy, mode,
and refused-command state is reported in `STATUS[5..7]`. `FEATURES[19]` may assert
only when the sweep/selftest logic is elaborated. The tier is COMPLETE: VERSION
read `0x52454109` at v0.9 (now `0x5245410B`, v0.11) — tier byte stays ODD by permanent contract (REA-REQ-806). <!-- rea-magic:historical -->
[`docs/FDD_REA_TRUST_TIER_V08.md`](docs/FDD_REA_TRUST_TIER_V08.md) is the
authoritative design document.

### Mixed-op AND comparator array (`TRIG_MODE` bit[2], RTL-P3.647)

The single comparator carries one op in `TRIG_MODE[7:4]`, so it expresses one
condition (`==`/`!=`/`<`/`>`/edge) or an all-`==` fold. For a mixed-op AND —
e.g. `counter < 5 AND fsm_state == 1`, or two edges — set `array_enable`
(`TRIG_MODE` bit[2]) and program up to `G_TRIG_CONDS` slots: for each slot,
write `COND_SEL=k` then `COND_CFG` (`{valid,op,width,field_lsb}`) and `COND_VAL`
(right-aligned compare value). The FSM applies each slot's op to its masked
field `probe[field_lsb +: width]` and **ANDs all valid slots**; invalid slots
don't block, and an all-invalid array never fires. Per-condition compare values
are ≤32 bits (a full-width `==` uses the single-comparator path). Inert when
`array_enable=0`; `seq_enable` (bit[1]) takes precedence. `REAClient.configure`
programs the slots from `REAConfig.conditions`; `rr ila` composes them from
signal-named trigger conditions.

### Multi-stage trigger sequencer (REA-P3.7)

A sequence trigger fires only after a series of patterns has appeared **in
order**: stage 0 must match, then stage 1, and so on; the final stage's match
is the trigger. Elaborate it with `G_TRIG_STAGES` (1..4) on `rr_rea_top` or
any vendor wrapper. The default, 0, elaborates no sequencer: the core is the
pre-v0.15 one, the SEQ window decodes nowhere and `TRIG_MODE` bit[1] is
ignored. `FEATURES[30:28]` reports the depth (0 = none); a host reads it only
from a core whose `VERSION` is at least `0x5245410F`. <!-- rea-magic:historical -->
`G_TRIG_STAGES > 4` halts elaboration, because the window holds four stages
(REA-REQ-967).

Program it while disarmed, then arm (the configuration is latched on arm, like
the comparator array):

1. For each stage K below `G_TRIG_STAGES`, write `SEQ_CFG` at
   `0x40 + 20*K` (count_target in [15:0]), then `SEQ_VALUE` (+4) and
   `SEQ_MASK` (+8) one page at a time: `TRIG_WORD_SEL = p`, write the page,
   for p up to `ceil(G_SAMPLE_W/32) - 1`, then restore `TRIG_WORD_SEL` to 0.
2. Set `TRIG_MODE` bit[1] (`seq_enable`), which takes precedence over
   `array_enable` (bit[2]) and the single comparator.
3. Arm.

Each stage compares `probe & mask == value & mask` (masked equality; there is
no per-stage op). Stage K advances only while the sequencer is on stage K
(REA-REQ-601, REQ-605); a stage with count_target N > 1 needs N cumulative
matches before it advances (REQ-603); a non-final match never triggers
(REQ-604); an arm restarts at stage 0 (REQ-606). With bit[1] clear the stages
are ignored (REQ-600). The stage compares share the single comparator's
pipeline, whose depth does not depend on `G_TRIG_STAGES` (`TRIG_LATENCY`
unchanged), and the window's trigger cell is the final stage's matching sample
(checked on a 40-bit, 3-stage core in test_rea_sequencer_top_p3_7).

`+0x0C`/`+0x10` (value_b/mask_b, reserved for compound stage conditions),
`SEQ_CFG` bits above [15:0], and every address of a stage at or beyond
`G_TRIG_STAGES` drop writes and read 0 (REA-REQ-607). The stage configuration
crosses to the sample clock through `rr_rea_sync_word` (`u_cdc_seq_*`), so the
scoped constraints on every vendor bound it like the other configuration words.
The host side (`REAConfig` stages, `rr ila` `trigger.mode: sequence`) is
routertl RTL-P2.1400.

### External board-pin trigger (`TRIG_MODE` bit[3]/bit[8], RTL-P3.266)

A package-pin input `ext_trigger_i` (exposed on every vendor wrapper since 1.8.0,
REA-P3.6; before that only on `rr_rea_jtag_xilinx7`; synced
into the sample-clock domain in `rr_rea_top`) lets a **board pin** participate
in the fire decision — an oscilloscope trigger-out, another FPGA's
`trigger_out` (cross-board sync), or a button. The user routes the pin in their
top + XDC. Enable with `TRIG_MODE` bit[3] (`ext_en`); bit[8] (`ext_and`)
selects the combine:

| `ext_en` | `ext_and` | Fire condition |
|---|---|---|
| 0 | – | internal trigger only (pin ignored — back-compat) |
| 1 | 0 (OR)  | `internal_hit OR ext_pin` — fire on either |
| 1 | 1 (AND) | `internal_hit AND ext_pin` — fire only when both (AND with the auto-trigger internal = "external pin only") |

`trigger_out` (the trig_xbar drive) pulses only on the **true** local fire, so
in AND mode a comparator-only match (pin low) does not ping-pong coupled cores.
Distinct from the trig_xbar `trigger_in` CDC pulse (REA-REQ-400/401), which is
an on-chip cross-core sync and stays an independent OR. A level / wide-pulse
external trigger is synchronized with a double-flop; sub-sample-period pulses
are not guaranteed to be seen. Verified on nvc by REA-REQ-410..413; the
board-pin route + a real scope/cross-board fire is integrator-validated.
`rr ila` sets the bits from `trigger.external: { mode: or|and, signal: <pin> }`.

### Force trigger (`CTRL` bit[2], `STATUS` bit[9], REA-P2.28)

The Vivado ILA "Run Trigger Immediate": capture what the design is doing now,
without reprogramming the trigger. Writing `CTRL` with bit[2]
(`C_CTRL_BIT_FORCE_TRIG`) set flips a toggle that crosses to `sample_clk_i`
through `rr_rea_pulse_xfer` like ARM and RESET.

- **Armed and waiting.** The core triggers in the sample cycle the pulse
  arrives, whatever the trigger pattern. The sample stored in that cycle is
  the trigger cell. A force bypasses the pretrigger hold-off (REA-P2.37): it
  triggers when it arrives also while fewer than `PRETRIG` samples have been
  stored since the arm, and `PRETRIG_VALID` then reports the shorter
  pre-trigger window (REA-REQ-972, REA-REQ-981). The `PRETRIG` samples before it are the pre-trigger
  window and `POSTTRIG` sets the post-trigger depth, as for a pattern
  trigger. Decimation and storage qualification still apply to which samples
  are stored. `PRETRIG_VALID` counts the pre-trigger cells written since the
  arm, capped at `PRETRIG` (REA-REQ-972).
- **Idle, already triggered, or done.** The command is ignored. It sets no
  status bit and does not move the trigger cell, `START_PTR` or
  `PRETRIG_VALID` (REA-REQ-973).
- **`STATUS[9]` forced** reads 1 when this capture's trigger came from the
  command and 0 when it came from the pattern (a pattern hit in the same cycle
  wins). Arm and soft reset clear it. A forced trigger does not pulse
  `trigger_o`: it is a host command, not a probe event (REA-REQ-974).
- **Discovery.** `FEATURES` has no free bit, so a host uses the bit only on a
  core whose `VERSION` is at least `0x52454111` (v0.17). On an older core the <!-- rea-magic:historical -->
  write is dropped and the core keeps waiting.
- **Order.** Arm first. The host should see `STATUS[0]` armed before it
  forces: a force that reaches the core before the arm is ignored.

The fix that came with it (REA-P2.28): with no decimation or qualification,
`PRETRIG_VALID` for an unpipelined trigger (`trigger_i`, force) used to
subtract the comparator pipeline depth (`TRIG_LATENCY`), as if the trigger had
come through the comparator. A capture triggered fewer than `PRETRIG +
TRIG_LATENCY` samples after the arm under-reported its pre-trigger cells by up
to `TRIG_LATENCY`, and the host trimmed real samples.

### Pretrigger hold-off (`TRIG_MODE` bit[9], REA-P2.37)

The default since v0.21 (`ip.yml` `1.16.0`): an armed core's
**trigger-condition matcher** takes no trigger until `PRETRIG` samples have
been stored since the arm. A capture the matcher triggers then always holds
the pre-trigger history the host asked for.

| `TRIG_MODE` bit[9] (`no_holdoff`) | Behaviour |
|:---:|:---|
| `0` (reset value; what every host that writes `TRIG_MODE` without the bit leaves) | Hold-off ON. A matcher condition (or a `trigger_i` pulse) on a sample with fewer than `PRETRIG` stored samples since the arm is ignored. The first condition on a later sample is the trigger. The trigger cell has exactly `PRETRIG` post-arm samples before it, and `PRETRIG_VALID` = `PRETRIG` (REA-REQ-981). |
| `1` | Hold-off OFF, the pre-v0.21 behaviour. The core triggers as soon as it is armed. `PRETRIG_VALID` counts the post-arm pre-trigger cells, so the host can see a short window (REA-REQ-982). |

| Trigger source | Hold-off |
|:---|:---|
| Single comparator, edge ops (`RISE`, `FALL`) | applies |
| Comparator array (mixed-op AND) | applies |
| Sequencer (its stages do not advance during the fill) | applies |
| External pin `ext_trigger_i` (OR and AND) | applies |
| Cross-core `trigger_i` | applies |
| `CTRL[2]` force | **bypassed**: triggers in the cycle it lands (REA-REQ-972) |
| `G_ARM_AT_RESET` boot event | **bypassed**: the boot capture triggers with whatever pre-trigger has been stored (REA-REQ-977) |

- **Ignored, not queued.** A condition that holds during the fill is not
  taken later: a `trigger_i` pulse in the fill is dropped, and an edge in the
  fill is not taken after it.
- **Force.** An explicit host command triggers when it arrives. A force
  during the fill triggers the capture at once (`STATUS[9]` forced), and
  `PRETRIG_VALID` reports the pre-trigger cells stored since the arm, fewer
  than `PRETRIG`. A force on an idle, triggered or done core is still
  ignored (REA-REQ-973).
- **Boot capture.** A `G_ARM_AT_RESET` core runs its boot capture with the
  hold-off off, whatever `G_RESET_TRIG_MODE` bit[9] says: a configured boot
  event early after `sample_rst_i` deasserts still triggers the capture, and
  `PRETRIG_VALID` reports the cells stored before it. The next host arm
  latches `TRIG_MODE` bit[9] as usual.
- **Reported, never silent.** For both bypasses `PRETRIG_VALID` is the count
  of pre-trigger cells that belong to the capture; a value below `PRETRIG` is
  a short window the host must report.
- **Counts stored samples.** Under decimation or storage qualification the
  fill is `PRETRIG` **stored** cells, like every other window length.
- **`PRETRIG = 0`.** No hold-off: the first armed sample can trigger.
- **Latched on arm.** Write bit[9] while disarmed, like the other enables.
- **Discovery.** `FEATURES` has no free bit, so the hold-off is advertised by
  the identity word `VERSION`: `0x52454115` (v0.21) and later. A host sets
  bit[9] only on such a core. On an older core there is no hold-off and the
  bit is ignored: the host compares `PRETRIG_VALID` with the `PRETRIG` it
  wrote, and a smaller value is a short capture it must report.
- **Host side is not in this package.** The `rr ila capture` half lives in
  routertl:
  `TODO(RTL-P2.2693): rr ila capture does not report the stored pre-trigger
  count and trigger index in its text and --json output, does not print a
  WARNING naming the requested and stored PRETRIG counts or exit non-zero on a
  short capture, has no --allow-short-pretrigger, sets TRIG_MODE bit[9] without
  gating it on VERSION >= 0x52454115, and its help does not state the hold-off
  or its default — failure: rr returns a short capture with exit 0 and no
  warning on an older core or with hold-off off.`

Why (REA-P2.37, field use 2026-11-22): an edge-trigger capture armed with
`PRETRIG` 3000 and `POSTTRIG` 1095 took its trigger 964 samples after the arm.
The host returned 2060 samples instead of 4096, with no warning and exit 0, and
the event in the missing history was lost. On a repeating signal that happens
at a random arm phase, so it read as an intermittent instrument fault; two of
eight captures that night were short.

How (`rr_rea_capture_fsm`): `pre_full_r` is a register kept equal to
`since_arm >= PRETRIG`. A sample enters the trigger pipeline as a candidate
only while `pre_full_r` or `no_holdoff` is set, so the pipelined matcher
sources need no gate in the fire path. `trigger_i` is gated by the same two
flops; the force is not gated. `no_holdoff_r` resets to 1, so the
`G_ARM_AT_RESET` boot capture runs with the hold-off off until the first host
arm latches the register bit.

### Cross-core trigger (`trigger_i`, `trigger_o`, `trigger_pulse_o`, REA-P2.29)

One trigger event freezes several REA cores in the same capture, each on its
own sample clock. Every core (`rr_rea_top` and every vendor wrapper) has
three trigger ports, all in its `sample_clk_i` domain:

| Port | Dir | What it is |
|---|---|---|
| `trigger_i` | in, default `'0'` | 1-cycle pulse, synchronous to `sample_clk_i`. An armed, untriggered core triggers on the sample stored in that cycle, whatever its trigger pattern. No `TRIG_MODE` bit enables it. Idle, triggered or done: ignored (REA-REQ-400, REA-REQ-975). During the pretrigger fill with the hold-off on: ignored (REA-P2.37, REA-REQ-981) |
| `trigger_o` | out | Toggle: flips once per **local** fire (the core's own pattern, after `ext_and`). The level `rr_rea_trig_xbar` expects |
| `trigger_pulse_o` | out | The same local fire as a pulse, high for exactly one `sample_clk_i` cycle, the cycle before `trigger_o` flips (REA-REQ-976) |

A fire that came from `trigger_i` or from a `CTRL[2]` force is not local: it
does not flip `trigger_o` and does not pulse `trigger_pulse_o`, so two coupled
cores cannot ping-pong (REA-REQ-401, REA-REQ-974). `STATUS[9]` stays 0 for a
`trigger_i` fire, which is not a force.

**Two cores on different clocks.** Use `rr_rea_trig_xbar`, which crosses each
toggle with `rr_rea_pulse_xfer` into the other core's clock:

```vhdl
u_xbar : entity rr_rea.rr_rea_trig_xbar
    port map (clk_a_i => clk_a, rst_a_i => rst_a, toggle_a_i => trig_a,  -- u_a.trigger_o
              pulse_a_o => xin_a,                                         -- u_a.trigger_i
              clk_b_i => clk_b, rst_b_i => rst_b, toggle_b_i => trig_b,  -- u_b.trigger_o
              pulse_b_o => xin_b);                                        -- u_b.trigger_i
```

Arm every coupled core before the event, then read each core's window. With
the pretrigger hold-off on (the default since v0.21) a receiving core ignores
a `trigger_i` pulse until it has stored `PRETRIG` samples since its arm
(REA-REQ-981). Arm it at least `PRETRIG` of its samples before the peer can
fire, or set its `TRIG_MODE` bit[9] to take the pulse at once with a short
window. The
trigger cell of a core triggered through the xbar is that core's own sample a
few of its clock cycles after the firing core's `trigger_o` flipped (two sync
flops and an edge flop in `rr_rea_pulse_xfer`). On the nvc test harness it is
2 samples after the one present when `trigger_o` flipped; the test bounds it
at 4. The window, `PRETRIG_VALID` and `POSTTRIG` work as for
a force: no comparator pipeline lag. On a `G_QUAL_CONDS > 0` build `trigger_i`
is staged one cycle with the other sample-side inputs (REA-P2.11).

**Two cores on the same clock.** No crossing is needed: connect
`u_a.trigger_pulse_o` to `u_b.trigger_i` (and back, if either may fire first).
`trigger_pulse_o` is a flop and `trigger_i` does not reach it, so the loop
has no combinational path.

**What is not supported.** `trigger_i` is not synchronized inside the core.
An asynchronous or off-chip trigger goes to `ext_trigger_i`. The xbar has two
ports (N = 2). `rr ila` arms each core separately; it has no single command
that arms several cores together.

Before 1.14.0 `rr_rea_top` had no `trigger_i` port. The capture FSM's
`trigger_i` was left at its default `'0'`, so `rr_rea_trig_xbar` reached no
core, and `trigger_o` was only ever a toggle. Verified on nvc:
`test_rea_cross_trigger_top_p2_29` (two `rr_rea_top` cores, 8 ns and 13 ns
clocks, through the xbar), and the per-wrapper port checks in
`test_rea_wrapper_generics_{xilinx7,intel}_p3_6` and
`test_rea_wrapper_cross_trigger_microchip_p2_29`. Not yet seen on silicon.

### Boot-time reset-armed capture (`G_ARM_AT_RESET`, `STATUS` bit[10], REA-P2.32)

Normally `rr_rea_capture_fsm` leaves `sample_rst_i` disarmed (`STATUS[0] = 0`)
and waits for a host `CTRL` arm write over JTAG or AXI4-Lite. A boot-time event
— a reset sequencer, PLL lock, DDR calibration edge, or first configuration bus
transaction that finishes before the host attaches — is therefore gone before
`rr ila capture` can arm the core.

Setting `G_ARM_AT_RESET => true` (default `false`, so every existing build is
bit-identical) on `rr_rea_capture_fsm`, `rr_rea_regbank`, `rr_rea_top` or any
vendor wrapper (`rr_rea_xilinx7`, `rr_rea_intel`, `rr_rea_microchip`,
`rr_rea_jtag_microchip`) brings the core out of `sample_rst_i` **already
armed** (`STATUS[0] = 1`, `STATUS[10] = 1`) with the synthesis-time reset
configuration:

| Generic | Type | Default | Reset register / field when `G_ARM_AT_RESET = true` |
|---|---|---|---|
| `G_ARM_AT_RESET` | boolean | `false` | Arms on `sample_rst_i` deassertion and sets `STATUS[10]` (`armed_at_reset`) |
| `G_RESET_PRETRIG` | natural | `0` | `PRETRIG` (0x14) and FSM pre-trigger depth |
| `G_RESET_POSTTRIG` | natural | `0` | `POSTTRIG` (0x18) and FSM post-trigger depth |
| `G_RESET_TRIG_MODE` | natural | `0` | `TRIG_MODE` (0x20) |
| `G_RESET_TRIG_VALUE` | natural | `0` | `TRIG_VALUE` word 0 (0x24; upper words 0) |
| `G_RESET_TRIG_MASK` | natural | `0` | `TRIG_MASK` word 0 (0x28; upper words 0) |
| `G_RESET_DECIM` | natural | `0` | `DECIM` (0xB0, low 24 bits) |
| `G_RESET_COND_CFG` | natural | `0` | Comparator slot 0 `COND_CFG` bits `[30:0]`; non-zero sets `valid` (`[31] = '1'`) |
| `G_RESET_COND_VAL` | natural | `0` | Comparator slot 0 `COND_VAL` (slots `1..G_TRIG_CONDS-1` reset to 0) |
| `G_RESET_QUAL_MODE` | natural | `0` | `QUAL_MODE` (0xB4, bits `[1:0]`, when `G_QUAL_CONDS > 0`) |
| `G_RESET_QUAL_CFG` | natural | `0` | Qualifier slot 0 `QUAL_CFG` bits `[30:0]`; non-zero sets `valid` (`[31] = '1'`, when `G_QUAL_CONDS > 0`) |
| `G_RESET_QUAL_VAL` | natural | `0` | Qualifier slot 0 `QUAL_VAL` (when `G_QUAL_CONDS > 0`) |

- **Zero host writes to capture.** When the boot transition matches the reset
  trigger configuration after `sample_rst_i` deasserts, the FSM triggers, fills
  `G_RESET_POSTTRIG` post-trigger samples, freezes the DPRAM (`STATUS[2:0] =
  "110"`), and triggers the readback-integrity CRC sweep (`STATUS[4] = 1`,
  `CRC_SAMPLE`, `CRC_TS`, `CAPTURE_EPOCH = 1`). When the host later attaches, it
  reads the frozen window through the standard `START_PTR` / `CAPTURE_LEN` /
  `PRETRIG_VALID` / `DATA_BASE` (or AXI-Stream) path without issuing any `CTRL`
  write (REA-REQ-977).
- **No pretrigger hold-off on the boot capture** (REA-P2.37, REA-REQ-981).
  The boot event triggers the capture when it matches, also when fewer than
  `G_RESET_PRETRIG` samples have been stored since `sample_rst_i` deasserted;
  `PRETRIG_VALID` then reports how many were. `G_RESET_TRIG_MODE` bit[9] is
  ignored.
- **`CAPTURE_EPOCH` starts at 1.** The reset arm is the build's first accepted
  arm, so `rr_rea_trust_core` (generic `G_ARM_AT_RESET`) loads `CAPTURE_EPOCH`
  with 1 on `sample_rst_i`, not 0. The boot capture completing does not move it;
  the first host arm moves it to 2 (REA-REQ-807). With `G_ARM_AT_RESET = false`
  it resets to 0, as before.
- **Register-bank mirror.** `rr_rea_regbank` initializes `PRETRIG`, `POSTTRIG`,
  `CAPTURE_LEN`, `TRIG_MODE`, `TRIG_VALUE`, `TRIG_MASK`, `DECIM`, slot 0 of
  `COND_CFG`/`COND_VAL`, and (when `G_QUAL_CONDS > 0`) `QUAL_MODE` and slot 0 of
  `QUAL_CFG`/`QUAL_VAL` to the same `G_RESET_*` values on reset, so a host
  attaching after boot reads the exact window geometry and trigger configuration
  that framed the capture, and the CDC lines hold matching quasi-static values.
- **`STATUS[10]` (`armed_at_reset`) and selftest protection.** `STATUS[10]`
  asserts out of `sample_rst_i` when `G_ARM_AT_RESET = true` and stays `1` while
  the core waits for the boot event and after the boot capture completes
  (`done = 1`). `rr_rea_top` drives the fill FSM's refusal input with
  `armed OR armed_at_reset`, and the FSM also refuses while `triggered`, so
  `rr_rea_fill_fsm` refuses any `SELFTEST_CTRL` fill toggle (`STATUS[7] = 1`,
  `selftest_refused`) both while the reset-armed core is waiting and while it
  holds the completed boot capture, preventing `rr ila selftest` from
  clobbering the boot window before it is read. A host `CTRL[1]` soft reset or
  `CTRL[0]` re-arm clears `STATUS[10]` and transitions the core to normal
  host-controlled operation; after `CTRL[1]` the next selftest fill is
  accepted (REA-REQ-978).
- **An unconfigured reset trigger is refused at elaboration** (REA-P2.33,
  REA-REQ-980). The `G_RESET_*` generics are the whole trigger of a reset-armed
  core, and their defaults (all 0) are an EQ compare on an empty mask, which
  matches every sample: such a core would trigger on the first sample after
  `sample_rst_i` and freeze a window of reset, never the boot event.
  `rr_rea_capture_fsm` (so `rr_rea_top` and every wrapper) fails elaboration
  through the static range constant `C_RESET_TRIG_GUARD`, plus a readable
  assert, when `G_ARM_AT_RESET = true` and either `TRIG_MODE` bit[2] = 0,
  `TRIG_MODE[7:4]` = EQ and the `G_RESET_TRIG_MASK` bits inside `G_SAMPLE_W`
  are all 0, or bit[2] = 1 with comparator slot 0 valid, op EQ and a 0-bit
  field (or a field LSB at or above `G_SAMPLE_W`). With `TRIG_MODE` bit[3] and
  bit[8] (external pin, AND) the pin decides, and the build is legal. A non-EQ
  op on an empty mask never fires and is also legal: the core waits for
  `trigger_i`. Set `G_RESET_TRIG_MASK` (or `G_RESET_COND_CFG`) to the boot
  event.
- **Readable through the AXI4-Lite door.** With `G_REG_IFACE = "external"`
  behind `rr_rea_axi4lite`, a boot capture that completes while the PS holds
  `aresetn` low, or before it starts the AXI clock, is read after the release
  with AXI reads only: `STATUS` triggered | done | crc_valid | armed_at_reset,
  the `G_RESET_*` geometry and trigger registers, `CAPTURE_EPOCH` 1, the
  window, and a `CRC_SAMPLE` that matches the buffer (REA-REQ-979,
  `test_rea_arm_at_reset_axi4lite_p2_33`). `crc_valid` reads 0 until the capture's CRC
  sweep ends: 432 sample cycles after `done` at `G_DEPTH` 64 with a 32-bit
  timestamp plane (measured).
- **Warm reset and the wide registers** (REA-P2.42, RTL-P2.897). A
  `sample_rst_i` after a host arm brings the boot configuration back into the
  wide comparator, sequencer and qualifier value/mask registers as well as the
  control state. The wide registers stay off the `sample_rst_i` tree: one
  control flop, set with `sample_rst_i` and cleared at the first edge after it,
  reloads them at every edge that sees the reset (a 1-edge reset included) and
  at the first edge after release. With a reset that spans at least one rising
  edge of `sample_clk_i` (the port rule below), the first compare after release
  uses the boot configuration. An arm on that first edge after release is taken
  by the control state and the wide registers together (the host
  configuration).
  **Port rules for a direct `rr_rea_capture_fsm` instance:**
  - Hold `sample_rst_i` high at one rising edge of `sample_clk_i` at least. A
    shorter pulse resets the control state, but the reload lands on the first
    edge after it, so that edge still compares with the host values.
  - Keep `arm_pulse_i` low while `sample_rst_i` is high. The control state
    ignores such an arm, but the wide registers would load it, leaving host
    values under a reset-armed core; a simulation-only assertion reports it.

  `rr_rea_top` and every wrapper meet both rules by construction: the reset
  synchronizer holds the core's reset for two edges or more, and the arm
  crossing is reset by the same reset.
- **`G_ARM_AT_RESET = false` ignores every `G_RESET_*`**, even non-zero ones:
  `STATUS = 0`, `CAPTURE_EPOCH = 0`, every register a `G_RESET_*` would load at
  its pre-P2.32 reset value, and the reset trigger pattern does not fire the
  core (REA-REQ-977, `test_rea_arm_at_reset_false_ignores_reset_generics_p2_32`).
- **Host side is not in this package, and it is not done.** Two REA-P2.33
  completion criteria are host work in routertl, tracked as RTL-P2.2187: a
  debug-yml key for `G_ARM_AT_RESET` and the `G_RESET_*` generics (`rr schema`),
  and an `rr ila` report of a capture armed at startup, with a capture mode that
  reads the frozen window without re-arming. Neither exists. Checked against
  routertl `d31a3ea14` on 2026-11-25: `rr schema` has no such key, `sdk/` never
  names `STATUS[10]` / `armed_at_reset` or `VERSION` `0x52454113`, and <!-- rea-magic:historical -->
  `rr ila capture` always arms the core, which discards a boot capture. Until
  RTL-P2.2187 lands, read a boot capture with register reads only (no `CTRL`
  write).
- **Discovery.** The boot capture arrived with the v0.19 tier
  (`rea_regbank.yml` `0.15.0`, `ip.yml` `1.15.0`; the REA-REQ-980 refusal
  since `ip.yml` `1.15.2`); a host gates it on `VERSION` at least that tier.
  The current tier is `0x52454115` (v0.21, REA-P2.37).

### Write-side source (`SOURCE` 0x3C, RTL-P2.837)

The read-side path (probes → capture) has a write-side counterpart: an
**ISSP-style source** that lets the host drive control bit(s) **into** the
design from JTAG (System Console / xsdb) — mirroring Intel ISSP "source"
semantics vs the read-only "probe". The motivating case: a downstream BIST FSM
that auto-fires the instant `cal_success` asserts, finishing in low
milliseconds — far faster than arming REA over System Console (~10 s). Gate the
FSM's start on a source bit and the race is gone: program, arm REA at leisure,
then assert the source bit to release.

- **Register.** `SOURCE` (0x3C) is a plain RW register. Its low `G_NUM_SOURCE`
  bits are exposed on the wrapper's `source_out` port; upper bits round-trip on
  readback but never drive the port. Declare the bits in the debug-core yml:

  ```yaml
  sources:
    - { signal: bist_enable, width: 1 }   # bit 0 of SOURCE
  ```

  List order fixes each signal's bit offset (LSB-first by index), exactly like
  `probes` pack the sample word. The declared source-bit total must equal the
  synthesised `G_NUM_SOURCE`.

- **Safe default (the whole point).** `SOURCE` resets to 0 and the synchronizer
  flops init to 0 (GSR), so `source_out` powers up **all-zeros** and stays
  gated across config loads, arm, and reset — **nothing but an explicit
  `SOURCE` write releases it** (no auto-release). Wire it so a bit = 0 holds the
  DUT signal in its safe state, e.g. `bist_start <= bist_start_i and
  source_out(0)`; the reset default then gates by construction. Pinned by
  REA-REQ-700.

- **CDC (non-negotiable — reuse, don't reinvent).** Each source bit crosses
  `jtag_clk → sample_clk` through **`rr_rea_sync_word`** — the proven two-flop
  ASYNC_REG word synchronizer (REA-REQ-020/021) that already carries every REA
  config word (`trig_value`, `trig_mask`, `cond_*`, …). A **single flop is not
  sufficient** regardless of how slowly the JTAG side toggles: fan-out to
  multiple downstream gates can latch inconsistent values before a metastable
  flop resolves. The instance is `u_cdc_source` in `rr_rea_top.vhd`. Verified on
  nvc by REA-REQ-701 (release/re-gate lands in the sample_clk domain) and
  REA-REQ-702 (upper-bit isolation).

- **SDC (integrator MUST apply).** The `source_out` crossing is asynchronous
  and is constrained like every other REA crossing: `set_max_delay
  -datapath_only` at half the faster clock's period into the synchronizer's
  first stage (see "Clock-domain crossings", REA-P2.10). On Xilinx the
  BSCANE2 `TCK` and on Altera the `sld_virtual_jtag` `tck` must also be
  declared as clocks, or the whole JTAG domain is untimed (REA-P2.8; the
  shipped `rr_rea_scoped.xdc` / `rr_rea_scoped.sdc` do both, REA-P2.12). Leaving
  it implicit is an **unconstrained-but-reported-met STA trap**. Do not reach
  for `set_clock_groups -asynchronous`: it waives the crossing instead of
  bounding it. `rr_rea_top.vhd`'s `source_out` port comment restates this.

---

### Guarded DR (G_DR_GUARD, REA-P2.20)

An opt-in variant of the JTAG register DR, built to test one hypothesis about
the Arria 10 readback fault (RTL-P2.901). On that fault, every register value
with bit0 = 1 reads back as an all-ones DR while even values read exactly. The
hypothesis is that the trigger is the first bit shifted out after CAPTURE being
1. It is a hypothesis, not a named mechanism.

- **Default `false`:** the frozen 49-bit DR above, unchanged bit for bit. Every
  existing build and host is unaffected.
- **`true`** (`rr_rea_top`, `rr_rea_intel`; REA-REQ-968): the DR is 50 bits,
  LSB first: `[0]` guard, `[32:1]` data, `[48:33]` addr, `[49]` rnw. CAPTURE
  loads `0` into the guard and the register value into `[32:1]`, so the first
  bit out is 0 for every value. The host shifts 0 into the guard.
- **Discovery** (REA-REQ-969): `FEATURES[31]` reads 1 iff the guard is built on
  a JTAG door. FEATURES is even whenever `G_TRIG_CONDS` is even (bit 0 is its
  LSB; the default is 4), so on such a build it reads exact even on a part
  with the fault. An odd `G_TRIG_CONDS` makes FEATURES odd and unreadable
  there. The host must be told the framing (routertl
  RTL-P2.1527); it refuses a flag that disagrees with `FEATURES[31]`, never
  infers the framing from trial reads. rr-rea 1.11.0 advertised it at
  `FEATURES[23]`, a bit the host already read as sample liveness; 1.11.1
  moved it (REA-P1.1), and the host refuses a 1.11.0 guarded core.
- **Only on `rr_rea_intel`** today, because the fault is on the Intel SLD path.
  `rr_rea_xilinx7` and `rr_rea_jtag_microchip` do not expose it.
- `VERSION` stayed `0x5245410F` for it; the tier byte stays odd (REA-REQ-806). The <!-- rea-magic:historical -->
  guard is a FEATURES bit, not a VERSION bump.

The discriminator image (`examples/dr_guard_discriminator/rr_rea_dr_guard_discriminator_top.vhd`, a reference top outside the package source set; see `docs/dr_guard_discriminator.md`) puts a guarded and
an unguarded 256-bit core on one Arria 10 bitstream. The verdict table is fixed
in REA-P2.20 before the run.

### TAP mirror outputs (rr_rea_xilinx7, REA-P2.22)

`rr_rea_xilinx7` drives four optional outputs for a consumer that needs the raw
TAP signals of the REA's BSCANE2, for example to observe the live USER-chain
scan with its own logic (REA-REQ-970):

| Port | Driven from |
|---|---|
| `tap_tck` | BSCANE2 `TCK` |
| `tap_tms` | BSCANE2 `TMS` |
| `tap_tdi` | BSCANE2 `TDI` |
| `tap_tdo` | the `TDO` this core returns to BSCANE2 |

They are plain wires, may be left `open`, and change nothing for a design that
does not use them. `TCK`/`TMS`/`TDI` are the global JTAG passthroughs, so they
carry the whole scan, IR loads included; `tap_tdo` is only this core's
response. BSCANE2 `TMS` is connected for the mirror, which makes it an
unclocked primitive-output startpoint like `CAPTURE`/`SHIFT`/`UPDATE`/`SEL`/
`TDI` on 7-series; `constraints/rr_rea_xilinx7_scoped.xdc` bounds all six at
half the TCK period there. On UltraScale+ they are timed by the JTAG clock on
BSCANE2 `INTERNAL_TCK` instead (REA-P2.34, see "Which pin carries the JTAG
clock" below). A consumer that samples the mirrors on its own clock owns that
crossing and constrains it in its own XDC.

## Clock-domain crossings (REA-P2.10)

REA has two clock domains: `sample_clk_i` (the probed design's clock) and the
register clock (`tck_i` under `G_REG_IFACE = "jtag"`, `reg_clk_i` under
`"external"`). Every crossing lands on a synchronizer from `rr_rea_cdc.vhd`
(`rr_rea_sync_word`) or `rr_rea_pulse_xfer.vhd` (`rr_rea_pulse_xfer`, its own
file since 1.15.5).
Their destination flops (`s1`, `s2`, ...) carry `ASYNC_REG = "TRUE"`, and
since 1.8.1 each first stage also carries `syn_safe_cdc` (see "How each tool
recognises the synchronizers" below):

- **Register clock → `sample_clk_i`:** configuration words (PRETRIG,
  POSTTRIG, TRIG_*, DECIM, COND_*, QUAL_*, SEED, SOURCE) through
  `rr_rea_sync_word`; ARM, RESET, FORCE_TRIG (REA-P2.28) and FILL through
  `rr_rea_pulse_xfer` (toggle synchronizers).
- **`sample_clk_i` → register clock:** status and integrity words (armed,
  done, forced, CRC, epoch, selftest) through `rr_rea_sync_word`; publish and
  invalidate through `rr_rea_pulse_xfer`.

Rules the RTL keeps (REA-REQ-961):

- A synchronizer's first stage is driven straight from a flop in the
  source domain. The COND/QUAL slot expansion (a barrel shift from the
  compact `{op, lsb, width}` word) is registered in the register domain
  before it crosses. Before REA-P2.10 it crossed combinationally, and Vivado
  reported 17 x CDC-10 on the smallest build.
- Multi-bit words cross per bit and are **quasi-static**: write every
  configuration register while REA is disarmed, then arm. The ARM toggle
  crosses after the words have settled, and the FSM latches the wide
  comparator words on the arm pulse (REA-REQ-959). Vivado reports these
  crossings as CDC-6 (multi-bit, synchronized with ASYNC_REG). They are safe
  only under that write-then-arm protocol, which every host flow uses.

**Constraining an integration (REA-P2.8).** REA ships its own timing
constraints in `constraints/rr_rea_scoped.xdc` (REA-REQ-962). It is
declared in `ip.yml` `build.sources.xdc`, so a RouteRTL consumer gets it
automatically: rr records it in `ip.lock` and applies it as
`read_xdc -ref rr_rea_top`, scoped to each REA instance. The consumer adds no
timing constraints. The file:

- **Declares the JTAG clock.** `create_clock -period 33.333 [get_ports
  tck_i]`: 30 MHz, the fastest TCK a Digilent/Platform Cable drives. Vivado
  does not derive a clock on a user-instantiated BSCANE2 TCK. Without this,
  every register in the JTAG domain is unclocked (993 of them on the probe
  build) and "timing met" says nothing about them. If your cable runs TCK
  faster, raise the period accordingly.
- **Bounds every crossing.** `set_max_delay -datapath_only` into every
  synchronizer first stage (`*u_cdc_*/s1_reg*`) equal to half the faster of
  the TCK and sample periods. The bound is computed in the XDC from the live
  clock on `sample_clk_i`, never a literal.

**Which pin carries the JTAG clock (REA-P2.34).** `rr_rea_xilinx7` adds
`constraints/rr_rea_xilinx7_scoped.xdc` (`read_xdc -ref rr_rea_xilinx7`, listed
after `rr_rea_scoped.xdc` in `ip.yml`). Vivado models BSCANE2 differently per
family, so the file picks by the cell's `IS_SEQUENTIAL` property:

| Family | BSCANE2 in Vivado | JTAG clock source pin | BSCANE2 outputs (`CAPTURE` `SHIFT` `UPDATE` `SEL` `TDI` `TMS`) |
|---|---|---|---|
| 7-series | not sequential; no `INTERNAL_TCK` pin | `u_top/tck_i` (driven by BSCANE2 `TCK`), from `rr_rea_scoped.xdc` | unclocked startpoints: `set_max_delay -datapath_only` at half the TCK period (REA-P2.19) |
| UltraScale+ | sequential; outputs are clock-to-Q arcs of the hidden pin `INTERNAL_TCK`, and `INTERNAL_TCK` -> `TCK` is combinational | BSCANE2 `INTERNAL_TCK`: the tck_i clock re-declared there, same name and period | timed by that clock: fall launch, rise capture, half the TCK period |

On UltraScale+ the re-declaration overwrites the `tck_i` clock, so there is
one JTAG clock and it propagates `INTERNAL_TCK` -> `TCK` -> BUFG -> `tck_i`.
Before 1.15.3 `INTERNAL_TCK` had no clock: `check_timing no_clock` listed it,
the paths from the BSCANE2 into the `tck_i` registers were untimed, and the
rr no_clock gates (RTL-P2.1731 after synthesis, RTL-P2.1382 after route)
refused every UltraScale+ REA build. The REA-P2.19 bound is not applied there:
on a pin that is not a startpoint it raised CRITICAL WARNING [Constraints
18-515] six times and cut each path into a datapath-only segment. A second
clock of the same period on `INTERNAL_TCK` is not a fix either: Vivado rates
the pair "No Common Clock", Timed (unsafe). Measured with Vivado 2024.1 on the
routed kv260 (xck26) and zybo_z7_20 (xc7z020) rea_source_demo checkpoints,
2026-11-25.

Each command takes its objects from an `expr` ternary, `{}` on the family it
does not apply to, and is `-quiet` only so that `{}` is a no-op (Vivado
refuses an empty object list with [Vivado 12-4739]). The `get_pins` in the
branch that applies is not `-quiet`, so a pin missing on that family still
raises [Vivado 12-508]. A consumer constraint that creates its own clock on
BSCANE2 `TCK` or on `tck_i` cuts the `INTERNAL_TCK` clock off again on
UltraScale+; leave the JTAG clock to these files.

**Quartus (REA-P2.12).** `constraints/rr_rea_scoped.sdc` is the Intel/Altera
twin, declared in `ip.yml` `build.sources.sdc`. Quartus has no `read_xdc -ref`,
so rr applies it globally (after the consumer's own SDC) and the file scopes
itself by REA's entity names: `*|rr_rea_sync_word:*|s1*` and
`*|rr_rea_pulse_xfer:*|s1*`, which match in both Quartus Standard and Pro
netlists and cannot reach another IP's synchronizers. It:

- **Declares the JTAG clock** `altera_reserved_tck` at 33.333 ns, unless the
  consumer already clocks that port. Quartus does not do this itself: on a
  DE25 build (Quartus Pro 25.3.1, 2026-09-26) `report_ucp` listed
  `altera_reserved_tck` as an unconstrained clock (warning 332060), so every
  Altera REA build before 1.7.0 ran its JTAG domain untimed.
- **Bounds every crossing** in the Quartus CDC idiom, since Quartus has no
  `-datapath_only`: `set_false_path` removes the default inter-clock
  relationship and `set_net_delay -max -get_value_from_clock_period
  min_clock_period -value_multiplier 0.5` bounds the route into each first
  stage at half the faster period. The first stage is driven straight from a
  source-domain flop (REA-REQ-961), so that net is the whole datapath. On the
  DE25 build: 327 first stages, requirement 10.000 ns (0.5 x min(33.333, 20)),
  worst slack 8.725 ns; setup and hold met in both clocks.
- **Bounds the skew across each multi-bit word** (REA-P1.4): one
  `set_max_skew -get_skew_value_from_clock_period min_clock_period
  -skew_value_multiplier 0.8` per `rr_rea_sync_word` instance wider than one
  bit, so the bits of a word land within one destination period of each
  other and `s2` holds the whole word before the ARM toggle crosses
  (REA-REQ-959). Per instance, because one constraint over every `s1` would
  bound unrelated words against each other. The faster period is used, not
  the destination period: Design Assistant rule CDC-50007 still flags a word
  whose bound exceeds its source period. On the DE25 build (REA 1.12.3,
  Quartus Pro 25.3.1, fabric clock 100 MHz): 15 words bounded at 8.000 ns,
  measured skew at most 0.600 ns (7.400 ns least slack), CDC-50007 0 rows (13 before); the words
  are reported under CDC-50008 (Low, a constrained multi-bit bus).

The routertl DE25 and Arria 10 demos carry a `set_clock_groups -asynchronous`
in their own `constraints/timing.sdc`, but that file never reached their
Quartus project (only the board `master.sdc` did), so it was not in force.

**Libero (REA-P2.13).** `constraints/rr_rea_scoped_microchip.sdc` is the
SmartTime twin, declared in `ip.yml` `build.sources.sdc_per_vendor.microchip`
so rr applies it on Libero builds only (routertl RTL-P2.1392; with an older rr,
list it under your project.yml `sources.sdc`). SmartTime's SDC has no Tcl, so the file is three literal
commands: a 33.333 ns clock on `*/u_ujtag/UDRCK`, `set_max_delay 5.000` into
every `*/u_top/*u_cdc_*/s1*` (half the faster period for sample clocks up to
100 MHz; the inner `*` reaches synchronizers inside a generate, such as
`g_qual_cdc.u_cdc_qual_mode`), and `set_min_delay -33.333` on the same cells, because SmartTime
times hold across the two unrelated clocks where Vivado's `-datapath_only`
does not. On a PolarFire SoC Discovery build (MPFS095T, Libero 2025.2): without
it 2754 of 5033 checks were unconstrained (the whole 2524-check JTAG domain);
with it 0 of 7557, and no setup or hold violation.

Both bounds are written `-from [get_cells {*}]`, the only `-from` form
SmartTime scores (RTL-P2.2439, MPFS095T, Libero 2025.2, impossible bounds max
0.05 ns / min +30 ns): it reported 20 setup and 20 hold violations into
`u_cdc_*/s1:D`, while `-from [all_registers]` and a `-to`-only bound reported
none. Synplify rejects the `get_cells {*}` from-list at synthesis ("@E ... the
from list is incorrect") and drops the two bounds there only; that message is
expected and does not affect signoff.

Outside RouteRTL, add the same file with `read_xdc -ref rr_rea_top
rr_rea_scoped.xdc` after your own clocks are defined (Vivado), or
`set_global_assignment -name SDC_FILE rr_rea_scoped.sdc` after your own SDC
(Quartus). Under `G_REG_IFACE =
"external"` the register clock is yours: bound those crossings the same way
against your register clock (in RouteRTL, a `timing_contract` budget with
`formula: "0.5 * min(period.src, period.dst)"`).

Do not use `set_clock_groups -asynchronous` between the two domains. It
removes every inter-domain path from timing, including an unsafe one, so
a defect like the pre-P2.10 CDC-10 passes unseen.

**How each tool recognises the synchronizers (REA-P3.8).** Read from each
tool's own report on a util_field build (G_SAMPLE_W 80, G_QUAL_CONDS 1),
2026-09-26:

| Tool | Attribute it reads | Report evidence |
|---|---|---|
| Vivado 2024.1, xc7z020 | `ASYNC_REG` | All 1208 `s1` and 1208 `s2` flops carry it; `report_cdc` rates all 1207 clocked crossings Safe: CDC-3 "1-bit synchronized with ASYNC_REG property" and CDC-6 "Multi-bit synchronized with ASYNC_REG property", 0 "No ASYNC_REG". (The port-driven `u_cdc_ext_trig` has no input delay in the OOC build, so `report_cdc` skips it.) |
| Quartus Pro 25.3.1, Agilex 5 | none: `ASYNC_REG` is "Invalid assignment name" in `syn.ae.rpt` | Synchronizer identification is Auto. `report_metastability` lists every `u_cdc_*` instance (1207 chains) when both clocks are constrained, as `rr_rea_scoped.sdc` ensures, and "No synchronizer chains to report." when only the board SDC is read, leaving the JTAG clock unconstrained (DE25 REA demo build). Auto-found chains are left out of the design MTBF unless you enable "Analyze Auto-Detected Synchronizers for Metastability". |
| Libero 2025.2 (Synplify), MPFS095T | `syn_safe_cdc` | Without it, the Synplify CDC report rated 17 of 27 synchronizers "Divergence detected in the crossover path", and only the 10 safe ones reached placement as synchronizers (designer `cdc_synchronizer.csv`). With it, all 27 report SAFE_CDC YES and all 27 reach placement; timing is still met. |

The divergence Synplify flags is the source register also fanning out in its
own domain (into the register read-back, for example). It is safe because
each source is a flop (REA-REQ-961) and, in the same report, no source feeds
more than one synchronizer, so nothing reconverges in the destination
domain. `syn_safe_cdc` records that review. It does not remove the crossing
from timing: the scoped constraints bound it as above.

## Resources and Fmax per configuration (REA-P2.9)

Measured out-of-context, placed and routed: Vivado 2024.1, xc7z020clg400-1,
`sample_clk_i` constrained at 2.5 ns so the reported slack gives Fmax
(1000 / (2.5 - WNS)). Rows re-measured after REA-T3.2 (rr-rea 1.10.0 + the T3.2 retime). Targets live in `targets/util_*.yml`
(`rr queue submit synth --ooc --target targets/<name>.yml`, then `impl`);
`constraints/rea_fmax_ooc.xdc` adds only the sample clock, the shipped
`rr_rea_scoped.xdc` supplies TCK and every crossing bound.

| Config | Generics (others default) | LUT | FF | SRL | BRAM (RAMB36 tiles) | DSP | Fmax |
|---|---|---|---|---|---|---|---|
| util_min | SAMPLE_W 8, DEPTH 1024, TIMESTAMP_W 0, TRIG_CONDS 1 | 1021 | 1556 | 0 | 0.5 | 0 | 243 MHz |
| util_default | defaults (SAMPLE_W 12, DEPTH 4096, TIMESTAMP_W 32, TRIG_CONDS 4) | 1611 | 2529 | 0 | 5.5 | 0 | 213 MHz |
| util_field_noqual | SAMPLE_W 80, DEPTH 4096, TIMESTAMP_W 32 | 5385 | 5552 | 50 | 13 | 0 | 223 MHz |
| util_field | util_field_noqual + QUAL_CONDS 1 | 6246 | 6570 | 50 | 13 | 0 | 213 MHz |
| util_big | SAMPLE_W 256, DEPTH 8192, TIMESTAMP_W 32, TRIG_CONDS 8, QUAL_CONDS 4 | 35766 | 32187 | 72 | 72 | 0 | 134 MHz |
| util_seq3 | defaults + TRIG_STAGES 3 | 2130 | 3214 | 0 | 5.5 | 0 | 214 MHz |

**Fire-edge lag (REA-P2.45, 1.16.5).** At a fire through the trigger pipeline
the FSM loads the post-trigger count with the lag: the cells stored between the
triggering sample and the fire edge, plus that edge's store when counting
exactly (decimation or qualification). The lag is computed once, in
`min(C_PF_K, C_PTR_W)` bits plus a carry (`C_PF_K = clog2(C_PIPE_STAGES + 2)`).
It is never larger than `C_PIPE_STAGES + 1`, and it wraps with the write
pointer. On 1.16.4 a full-width subtract and increment in series fed the
count, the worst path of util_default (187.8 MHz against its 200 MHz floor).
A build whose pipeline is long for its buffer (`C_PF_K > C_PTR_W`, e.g.
`G_DEPTH` 64 behind a 488-bit, 4-condition trigger) computed the window-full
compare at the wrong modulus before 1.16.5. A decimated or qualified capture
whose lag wrapped the pointer could then end at the fire edge, up to POSTTRIG
cells short, or, when the lag plus the fire edge's store reached `G_DEPTH`
(lag 63 + 1 in that geometry), read as zero and store past the window,
overwriting its trigger cell. Simulation-only guards check the value loaded
at every pipelined fire against the full-width definition.

- **BRAM follows the block's aspect ratios, not the bit count.** Each capture
  plane (samples, and timestamps when `G_TIMESTAMP_W > 0`) is one
  `rr_rea_dpram` of `G_DEPTH x width`. A 7-series RAMB36 at depth D is
  (36K / D) bits wide rounded down to 1/2/4/9/18/36/72 (a RAMB18 half at
  half that), so a plane costs ceil(width / aspect-width) tiles:
  4096 deep = 4K x 9, 8192 deep = 8K x 4. That gives every measured row:
  12 x 4K = 1 RAMB36 + 1 RAMB18 = 1.5, + 32-bit timestamps 4 = 5.5;
  80 x 4K = 9 + 4 = 13 (as in the rr-openpiton kv260 REA build);
  256 x 8K = 64 + 8 = 72. Deep captures of wide words are the expensive
  corner: at 8K depth a tile holds 4 bits of each sample. The `memories:`
  ratchet in project.yml pins both planes to block RAM. The SRLs are the
  capture FSM's probe delay lines, not RAM.
- **Every row has its own resource budget** (REA-T3.1). `technical.resources`
  in requirements.yml is a list of build points (RTL-P2.1374): each
  `targets/util_*.yml` binds a `target:` point sized ~15 % over the larger of
  its routed row here and its OOC synth, and a selector-less fallback (the
  util_default row + ~15 %: 1850 LUT, 2900 FF, 6 RAMB36, 0 DSP) binds any
  build no point names, including a consumer's own elaboration. rr checks the
  bound point at synth and impl (RTL-P2.1351) and names it in the log
  (`budget target=util_field_noqual binds this build`); `rr contract report`
  lists every point. A new util target needs a point AND a row in this table,
  and an internal structural check (not shipped) fails until it has both.
  The Fmax floor is keyed the same way (REA-T3.3, RTL-P3.1878): util_big
  binds its own `sample_clk_i` floor of 115 MHz (~15 % under its routed
  134 MHz, which its qualifier compare sets by construction), and every other
  row keeps the 200 MHz fallback; `rr contract report` lists both tables.
  Fmax is judged at impl: an OOC synth reports no timing and defers it
  (RTL-D.356), so every row's synth exits 0 on resources alone.
- **Fmax is set by the store decision.** Since 1.4.2 (REA-P2.11) the
  window-full flag is a register kept in step with `post_count`, so the
  compare no longer sits between `post_count` and the store strobe: 1.4.1 gave
  217 / 179 / 182 / 139 MHz for the first four rows. What limits each row
  now is the decimation tick or trigger-config fan-in into the store and
  `post_count` logic. With `G_QUAL_CONDS > 0` the full-width qualifier
  compare sat in front of the store until 1.5.1, which registers it one
  cycle ahead (REA-P2.11 part 2, see "One cycle of store latency"):
  util_field 142 -> 201 MHz, util_big 87 -> 130 MHz. Those two rows are now
  limited by the qualifier compare itself (value/mask registers into the
  `qual_ok` flop), which grows with `G_SAMPLE_W x G_QUAL_CONDS`. Before REA-T2.5 (1.4.1) the
  PRETRIG_VALID chain capped util_min at 136 MHz and util_default at 145 MHz.
  REA-T3.2 took two more compares out of that logic, each now a register
  kept in step with its counter (sim-only guards check the equivalence every
  cycle): the decimation tick (`decim_count = 0`, a 24-bit zero-detect in
  front of the store strobe: util_field 197 -> 213 MHz) and each sequencer
  stage's `counter + 1 >= target` (in the fire path and the stage-advance
  logic: util_seq3 155 -> 214 MHz). Every row but util_big is now limited by
  the fire-lag load of `post_count` (`wr_ptr - fire_ptr`).

## Resources and Fmax on Quartus and Libero (REA-P3.10)

Measured **through the vendor wrapper on a harness top, placed and routed —
not out-of-context** (rr's OOC mode is Vivado-only, RTL-P3.1834, so these
rows are not directly comparable with the table above). rr-rea 1.8.0
(b44bf3b) consumed as an rr package; the harness feeds `probe_i` from a
`G_SAMPLE_W`-bit shift register on one input pin (so no probe bit folds to a
constant) and brings `trigger_o` / `source_o` to pins. Built with `rr queue
submit synth` then `impl`, `sample_clk_i` constrained at 2.5 ns, plus REA's
own vendor constraints: the shipped `rr_rea_scoped.sdc` on Quartus, and on
Libero `rr_rea_scoped_microchip.sdc` (REA-P2.13, not yet shipped: see
"Clock-domain crossings"). Every clock is constrained: Quartus report_ucp
lists 0 unconstrained clocks, and its only unconstrained paths are the
harness's own false-pathed pins; SmartTime's coverage report lists 0
unconstrained checks.
Counts are the REA hierarchy only (the wrapper instance), harness excluded.
Generics as in `targets/util_default.yml` and `targets/util_field.yml`.

| Config | Tool, part | Logic | FF | Block RAM | Fmax sample_clk | TCK |
|---|---|---|---|---|---|---|
| util_default | Quartus Pro 25.3.1, A5ED013BB32AE4SCS (DE25) | 1795 ALM (2129 ALUT) | 2726 | 24 M20K | 403 MHz | 80 MHz |
| util_field | Quartus Pro 25.3.1, A5ED013BB32AE4SCS (DE25) | 5724 ALM (6741 ALUT) | 7356 | 48 M20K | 395 MHz | 89 MHz |
| util_default | Libero 2025.2, MPFS095T-1FCSG325E | 3235 4LUT | 2808 | 10 LSRAM | 278 MHz | meets 30 MHz |
| util_field | Libero 2025.2, MPFS095T-1FCSG325E | 11964 4LUT | 7444 | 23 LSRAM | 260 MHz | meets 30 MHz |

- **Both capture planes land in block RAM on both tools, not in logic.**
  Quartus fit "RAM Summary": `u_dpram|mem_rtl_*` 4096 x 12 and
  `u_timestamp_dpram|mem_rtl_*` 4096 x 32, all M20K, "Total block memory
  bits 360,448" at util_default. Libero compile hierarchy report:
  `u_dpram` 3 and `u_timestamp_dpram` 7 "LSRAM (20K)"; at 4096 deep an LSRAM
  is 4K x 5, so a plane costs ceil(width / 5): 3 + 7 = 10, and 16 + 7 = 23 at
  80 bits. The Libero LUT and FF counts include the LSRAM interface logic
  (360 / 360 at util_default, 828 / 828 at util_field).
- **Quartus builds every plane twice on Agilex 5, and that is a device
  limit** (REA-P3.11). Each `rr_rea_dpram` appears as two RAMs, `mem_rtl_0`
  (single clock) and `mem_rtl_1` (dual clock). Port A writes and reads on the
  sample clock (the CRC sweep reads through `dout_a_o`), and port B reads on
  TCK, so Quartus keeps one copy per read port. That makes
  360,448 = 2 x (49,152 + 131,072) bits, and 24 M20K where one copy per plane
  would need about 10.
  - **Why no coding fixes it on Agilex 5.** One array with a read/write
    port A on one clock and a read port B on another is a dual-clock
    true-dual-port RAM, and the Agilex 5 M20K has no such mode. Quartus Pro
    25.3 rejects the Intel TDP template with a live port-B write: "Error
    (22556): Cannot synthesize dual-clock dual-port RAM logic ... not
    supported by the selected device family". The other three codings
    synthesize as two Simple Dual Port copies each: the shipped signal form,
    the same TDP template with the port-B write tied to '0', and a signal
    form that reads port A only when it does not write.
  - **Arria 10 class.** On 10AX115S2F45I1SG with Quartus 23.1 Std, the TDP
    template (a `shared variable`) infers ONE "True Dual Port" RAM per
    plane, whether the port-B write is tied to '0' or live, and so halves
    the RAM. The signal forms still build two copies there. It is not
    shipped: a non-protected `shared variable` is what RTL-P2.888 removed,
    because it fails strict GHDL under the esa-vhdl-strict profile, and the
    saving exists only on that family class. Reopen it only if a consumer
    needs the M20Ks.
  - **The redesign alternative does not work.** Removing the port-A read by
    moving the CRC sweep onto port B fails, because port B is clocked by
    TCK, and TCK only runs while the host is shifting.
  - **How it was measured (re-run it on a new family).** A scratch rr
    project instantiates the four codings side by side, each 4096 x 32 (the
    timestamp plane). Addresses and data come from LFSRs, and every output
    bit is XOR-reduced to a pin so nothing is pruned. It runs synthesis only
    through `rr queue`, and the result is read from the synthesis RAM
    Summary. The runs, all on 2026-09-27: Agilex 5 jobs `b20d2c557b32` (the
    live-port-B error) and `1cf43ae3e51b` (the other three); Arria 10 job
    `efef25b0ccdc` (all four).
- **What the Fmax numbers mean.** Quartus: the "Fmax Summary" (restricted
  Fmax, slow 0 C model). The fitter stops optimising once the 2.5 ns request
  is met or nearly met (setup slack +0.018 / -0.031 ns), so 403 and 395 MHz
  are where the request left it, not a ceiling. Its critical paths are the
  reset-synchronizer fan-out into the trigger token tree (util_default) and
  the decimation tick into `post_count` (util_field). Libero:
  1000 / (2.5 - WNS), worst of the three corners (WNS -1.100 ns,
  slow_lv_ht, at util_default), limited by `since_arm` into
  `pretrig_valid` (util_default) and `done` into `post_count`
  (util_field, WNS -1.339 ns). Libero placement moves these rows by tens of
  MHz: an earlier util_field build that differed only in the Libero SDC
  closed at 297 MHz, limited by the decimation count into the sample RAM
  write enable, 37 MHz apart. TCK: Quartus reports the
  JTAG clock's own Fmax; on Libero the 33.333 ns UDRCK clock meets with
  +2.1 ns or more of slack.
- **Elaboration.** This is the first 1.5-and-later rr-rea build on either
  tool (the Xilinx rows above were the only ones before). All four builds
  elaborate, place and route, so no elaboration defect was filed.

## Module hierarchy

```
rr_rea_top                       ← integration
├── rr_rea_jtag_xilinx7          ← BSCANE2 wrapper (HARD MACRO; mocked in sim)
├── rr_rea_jtag_iface            ← BSCAN → reg/burst protocol decoder
├── rr_rea_regbank               ← register map (jtag_clk domain)
├── rr_rea_cdc                   ← jtag_clk ↔ sample_clk word syncs (rr_rea_sync_word), reset sync
├── rr_rea_pulse_xfer            ← jtag_clk ↔ sample_clk toggle-pulse transfer
├── rr_rea_capture_fsm           ← trigger detect + sliding-window pointer math
└── rr_rea_dpram (sample buffer) ← BRAM-inferred dual-port
```

Each block has its own VHDL file, package-of-types, and cocotb testbench. None depend on a vendor primitive except `rr_rea_jtag_xilinx7`, which has a behavioral `_sim.vhd` mock for testbenches.

### Multiple REA cores — JTAG USER-chain selection (RTL-P3.642)

`rr_rea_jtag_xilinx7` instantiates **one** BSCANE2 on its `G_CTRL_CHAIN`
generic (`1`=USER1 default, `2`=USER2, `3`=USER3, `4`=USER4 → BSCANE2
`JTAG_CHAIN`). The whole core — control *and* data — lives on that one
USER chain. A design that needs **two** REA cores (e.g. one on a
`clk_sys` domain, one on `clk_ddr`) instantiates each with a **distinct**
`G_CTRL_CHAIN` (USER1 + USER2).

Host side: declare the matching chain in the debug-core yml with
`jtag_chain:` (canonical; alias `ctrl_chain:`, default `1`). `rr ila
capture --core <name>` calls `transport.select_jtag_chain()` before
arm/read so **every** JTAG access (control writes, status polls, and the
data-window block read) targets that core's USER IR — from the
part-specific table, taken from the BSDL (7-series and plain UltraScale
USER1=`0x02`/USER2=`0x03`; Zynq UltraScale+ USER1=`0x902`/USER2=`0x903`, which
xsdb receives as the little-endian bytes `0209`/`0309`; RTL-P2.1383). Before RTL-P3.642 the data-window read was
hard-pinned to USER1, so a second core on USER2+ was uncapturable.

> The wide USER1-control + USER2-burst read optimization (`read_block`
> fast path) is **chain-1-only** by construction — a core whose control
> chain is USER2 falls back to the (now chain-aware) single-frame block
> read. End-to-end two-core capture is verified on-silicon via the
> integrator runbook; the host code-path is unit-gated in
> `sdk/cli/tests/test_rea_chain_select_p3642.py`.

---

## Capture FSM contract (the core fix)

- Trigger latency is internally derived as
  `ceil(G_SAMPLE_W/8) + ceil_log2(G_TRIG_CONDS)`. Each width stage compares one
  8-bit slice into a registered `{eq,gt,lt}` token; condition-array fan-in uses
  registered binary AND levels. There is no user-selected pipeline depth.
- Every local result carries the matching sample's write pointer through the
  derived stages, so `trig_ptr` and DPRAM readback remain sample-relative. The
  on-chip crossbar `trigger_in` pulse remains immediate and still does not drive
  `trigger_out`.
- `wr_ptr` increments every `sample_clk` cycle while `!done`. **Free-running from reset.** Not gated by `armed`.
- `arm_pulse` sets `armed <= 1`, clears `triggered/done`. Does **not** touch `wr_ptr`.
- On the cycle `trigger_hit` fires (and `armed && !triggered`): `trig_ptr <= wr_ptr` AND `triggered <= 1`. With the pretrigger hold-off on (`TRIG_MODE` bit[9] = 0, the default since v0.21), a sample is a matcher trigger candidate, and `trigger_i` is taken, only once `PRETRIG` samples have been stored since the arm; a force and the boot capture bypass it (REA-P2.37).
- After trigger: count `posttrig_len` more cycles, then `done <= 1`, `start_ptr <= (trig_ptr - pretrig_len) mod DEPTH`.
- On arm: `overflow` asserts when `pretrig_len + max(posttrig_len, TRIG_LATENCY) >= DEPTH`; a legal re-arm or reset clears it. The TRIG_LATENCY samples stored while the trigger pipeline catches up land past the trigger cell whatever POSTTRIG says, so a larger request would overwrite its own oldest pre-trigger cells (REA-T2.6, v0.13). Hosts read TRIG_LATENCY and refuse such a window before arming.
- `dpram_we` is `!done` (always writes when capture is permitted).

This is where we explicitly diverge from the reference ELA design.

### Decimation (DECIM)

`DECIM` (0xB0) = N stores every (N+1)-th sample: `dpram_we` asserts on one
cycle in N+1 and `wr_ptr` advances only on those cycles (REA-REQ-500/501). All
window lengths count **stored** cells, never cycles:

- The trigger cell is the first sample stored at or after the triggering
  sample (the pointer pipeline carries the write position, so a trigger that
  lands between decimation ticks takes the next stored sample).
- The window is PRETRIG stored cells before the trigger cell, the trigger cell,
  and POSTTRIG stored cells after it. `done` rises on the cycle after the last
  of them is written, so every cell a host reads from `START_PTR` belongs to
  this capture (REA-REQ-960).
- `DECIM` is 24-bit (`decim_ratio_o(23 downto 0)`): writing values with bits set
  in [31:24] masks off the upper byte, and readback returns zero for bits
  [31:24], matching what the capture decimator uses (REA-P2.23, REA-REQ-971).
  Hosts refuse decimation values exceeding 24 bits.
- `PRETRIG_VALID` counts the samples stored after the arm and before the
  trigger cell, capped at PRETRIG, and never covers a cell the ring has
  overwritten (REA-REQ-963). The samples stored while the trigger pipeline
  catches up (at most `C_PIPE_STAGES` = TRIG_LATENCY) land past the trigger
  cell. Since v0.13 a window where they would reach the oldest pre-trigger
  cells is OVERFLOW (REA-T2.6), so in every legal window the count is exact.
  If an overflowing window is captured anyway, the core reports at most
  DEPTH - 1 - C_PIPE_STAGES, never a cell the ring overwrote.

Before REA-T2.4 (fixed in ip 1.3.1), a decimated capture stopped one stored
cell short whenever the trigger fired between ticks. `done` rose before the
last post-trigger cell was written, so the host read a stale cell from an
earlier capture as the final sample. The same subtraction of pipeline cycles
from a count of stores understated `PRETRIG_VALID` for an early trigger. Both
now use the exact stored-cell arithmetic that storage qualification already
used. `DECIM = 0` captures are unchanged.

---

## Test infrastructure

- Tests in `sim/cocotb/tests/rea/` (repo-root relative; `ip.yml` `build.simulation.test_dir`), runnable via `rr sim run <name>` (ROUTERTL-001 sanctioned engine).
- Each `sim/cocotb/tests/rea/test_*.py` ends with `engine.simulation.run_simulation(...)` per ROUTERTL-001.
- All expected values hard-coded per ROUTERTL-002.
- `requirements.yml` ties every `@requires(REA-REQ-N)` tag to a one-line description; `rr sim coverage-map` enforces the mapping.

---

## Mocking BSCAN

`rr_rea_jtag_xilinx7_sim.vhd` exposes the same port signature as the real Xilinx wrapper but lets the cocotb testbench drive `capture/shift/update/tdi/tdo` directly. Only piece in the hierarchy that can't run untouched in sim — and it's a ~50-line behavioral mock. A future Intel `sld_virtual_jtag` wrapper gets the same `_sim.vhd` treatment.

---

## Migration path

1. Land `rr_rea` v0.1 in `routertl-tool-index/tools/routertl/rea/`. **Done — v0.1 shipped 2026-04-29.**
2. Verify on Zybo against the unmodified reference host SW. **Done.**
3. Switch `examples/zybo_rea_demo/` to instantiate `rr_rea_xilinx7`. **Done.**
4. Sliding-window RTL fix (`mem_we_a = !done && store_enable` + `wr_ptr` not reset on arm) is first-party in `rr_rea`. **Done.**
5. Register `routertl/rea` in the IP registry — first-party debug IP for SDK users. **Done.**

## v0.2 — Host-side ownership (shipped 2026-04-29)

The on-chip RTL is unchanged from v0.1. v0.2 ships:

- **`REAClient` (routertl.sdk.cli.rea)** — first-party SDK host client owning the capture protocol (configure / arm / wait_done / capture). Uses the vendored transport for JTAG plumbing only. Replaces the vendored `Analyzer.capture()` in the `rr ila capture` bridge.
- **Batched dpram readback** — single xsdb `jtag sequence` for all DEPTH cells with `delay 20` between scans (matches the vendored transport's single-reg `READ_IDLE_CYCLES`, which is the timing that works on rr_rea's regbank). One round-trip instead of N. Verified on Zybo Z7-20: capture+read in 1.9 s for DEPTH=4096, down from ~5 s with the v0.1 single-reg fallback.
- **Native `start_ptr`-based rotation** — REAClient reads `ADDR_START_PTR` (0xC8) from the chip and rotates the buffer in software so the trigger sample lands at index `pretrigger` by construction. No timestamp dependency.
- **Synthetic `sample_clk` anchor channel (host-side)** — the bridge appends a 1-bit `sample_clk` channel to the wave_stream_v1 HELO descriptor and emits two sub-samples per real sample so RouteWave displays the clock at the *true* sample frequency (not sample_freq/2). Zero RTL/JTAG cost.

10 unit tests pin REAClient's contract; the existing 34 ila bridge tests carry through with extended fakes for the new transport surface.

---

## External register-bus port (lean profile)

`rr_rea_jtag_iface` is not the analyzer — it is one **bridge** that converts the
JTAG TAP into the plain register bus `rr_rea_regbank` speaks. `G_REG_IFACE`
selects which bridge drives that bus (RTL-P3.931):

| value | bus driven by | TAP ports |
|---|---|---|
| `"jtag"` (default) | `rr_rea_jtag_iface` | live |
| `"external"` | the `reg_*_i` slave ports | **inert**, `tdo_o` tied low |

Exactly ONE bridge exists in a given elaboration. Under `"external"` the TAP
decoder is **not instantiated** — two live masters on one register bus is
silent corruption, so it is not merely idled (REA-REQ-901). Under `"jtag"` the
`reg_*_i` ports have no effect and may be left dangling (REA-REQ-902).

Everything downstream of the bridge — regbank, CDC, capture FSM, comparator
array and the whole v0.8 trust tier — is identical silicon either way
(REA-REQ-900).

**The register bus is a REGISTERED-read bus.** Present the address with
`reg_rd_en_i` and hold it; a regbank register is on `reg_rdata_o` on the
**next** cycle, a `DATA_BASE` capture cell **two** cycles later (BRAM
synchronous read, then the RTL-P1.96 registered paging mux). A master that
samples in the same cycle it presents the address reads the PREVIOUS register;
one that waits a single cycle reads capture cells correctly for a regbank
register and reads the cell addressed *before* the read for the window
(REA-P2.4 found 1.1.0's bridge doing exactly that: the whole window came back
as physical cell 0 over AXI). Wait two cycles for every read — the safe rule
for both — as `rr_rea_axi4lite` now does (REA-REQ-904).

## AXI4-Lite bridge

`rr_rea_axi4lite` is the ready-made AXI4-Lite slave for the external port. It
presents a compliant AXI4-Lite interface and drives the register bus:

- Addressing: byte address, with the low 2 bits ignored (masked to `00` onto
  `reg_addr_o`), so narrow AXI reads (byte and halfword) at `+1..+3` return
  the full register word on the correct byte lanes of `rdata_o` (REA-P2.6).
- One AXI transaction produces exactly ONE register-bus operation. A write
  asserts `reg_wr_en_o` for a single cycle with address and data stable across
  it (REA-REQ-903/907). A double pulse on a TOGGLE register such as `CTRL`
  `arm_toggle` is a silent no-op — it arms and immediately re-arms.
- `aw` and `w` are accepted in **either order or simultaneously**
  (REA-REQ-905); several interconnects present `w` first under backpressure.
- Reads present the address, then wait **two** cycles before asserting
  `rvalid` — the regbank's registered-read cycle plus the `DATA_BASE` window's
  BRAM + paging-mux edge — so `rdata` is the addressed register or capture
  cell and never its predecessor (REA-REQ-904). `rvalid` therefore asserts
  three `aclk` edges after `arvalid` is accepted (was two in 1.1.0, which
  read the DATA window one cell stale — fixed in 1.1.1).
- `bvalid`/`rvalid` are held until their ready is seen and are never asserted
  before the transaction has been applied (REA-REQ-906).
- Responses are always `OKAY`. There is deliberately no decode error: the
  regbank reads unmapped addresses as zero and drops unmapped writes, and a
  debug bus that `SLVERR`s on an unknown offset turns a harmless probe into a
  bus fault.
- `wstrb` is honoured only as all-or-nothing: every rr_rea register is a whole
  32-bit word, several with side effects, so a sub-word write would be a silent
  half-action and is dropped instead (REA-P2.6: `wstrb_i` is latched when `wvalid_i`
  is accepted, so `W_APPLY` evaluates the transaction's own strobes rather than
  floating or subsequent bus state).

## Dump-path transports (REA-P2.4)

[`docs/DUMP_PATH_STRATEGY.md`](docs/DUMP_PATH_STRATEGY.md) is the plan; this
section is the contract it cites (REA-REQ-909..913). **JTAG stays the default
door.** Everything else is a *truck for the window after `STATUS.done`* — not
a second analyser, not a second register map, and never a MAC inside
`rr_rea`. Capture rate is `sample_clk` into BRAM and no transport changes it;
a transport changes only how fast the window leaves the chip.

**The 32-bit register map above is the protocol.** A transport moves either
`addr`/`data` words against that map, or the *window blob* defined below.
It adds no register, no version word and no re-mapping of its own — every
named register (`VERSION`, `STATUS`, `DATA_WORD_SEL`, `DATA_BASE`, …) sits at
the same offset and reads the same value through every door (REA-REQ-909;
`test_rea_dump_path_contract_p2_4` reads both doors on two real cores).
`wave_stream_v1` remains the host → RouteWave seam and is untouched by any of
this.

### Transport names

| Name | Moves | Status | Notes |
|---|---|---|---|
| `jtag` | register map via the TAP (`rr_rea_jtag_iface`) | **shipped** | Default; always sufficient for arm / status / small dump. |
| `axi_lite` | the same register map via `G_REG_IFACE = "external"` + `rr_rea_axi4lite` (mmap / UIO on a PS) | **RTL shipped (1.1.x); host = RTL-P2.1134** | Zynq/HPS: the CPU's existing Ethernet is the "Ethernet flavour". No FPGA MAC. |
| `axi_stream_window` | the window blob as one AXI-Stream burst after `done`; control stays on the register map | **RTL shipped (REA-P2.5)** | `rr_rea_axis_window`, elaborated by `G_AXIS_WINDOW`; advertised by `FEATURES[20]`. Read-only window mover on `m_axis_*`, NOT a second register master. Host = RTL-P2.1135. |
| `udp_window` | the same blob over a proven external MAC, packetiser outside `rr_rea` | **Icebox — REA-ICE.1** | Bare FPGA, no PS. `FEATURES[21]` reserved. |

**v1 = `jtag` + `axi_lite`** (REA-REQ-910). `axi_stream_window` is the
first burst truck and is RTL-adjacent to v1, not in it; `udp_window` is
owner-gated. Two live masters on one register bus remain forbidden — a core
has exactly one door (`G_REG_IFACE`), the TAP is not instantiated under
`"external"` (REA-REQ-901) and `reg_*_i` are inert under `"jtag"`
(REA-REQ-902) — until the dual-door arbiter ticket (REA-P3.4) says otherwise.

### Window blob

The payload every window transport carries, and the reference the burst /
UDP tests must compare against (`sim/cocotb/tests/rea_window_blob.py` is the
executable definition; a green AXIS dump that never compared against
`DATA_BASE` is not done). Frozen by REA-REQ-911/912:

- **Headerless.** All metadata — `SAMPLE_W`, `TIMESTAMP_W`, `DEPTH`,
  `CAPTURE_LEN`, `START_PTR`, `FEATURES` — comes from the register map first;
  the blob is only the cells. Framing (`tlast`, end-of-datagram) is the
  transport's: `tlast` on the last beat of the last plane.
- **`CAPTURE_LEN` cells** per plane, not `DEPTH`.
- **Plane-major:** the whole sample plane, then the whole timestamp plane iff
  `FEATURES[18]` (i.e. `TIMESTAMP_W > 0`).
- **Cell = `ceil(plane_w/32)` little-endian 32-bit words**, word *k* = plane
  bits `[32k+31:32k]`, final partial word zero-padded — byte-for-byte the value
  `DATA_BASE` returns with `DATA_WORD_SEL = k` and `DATA_PLANE_SEL` = plane. One
  paging rule serves both paths.
- **Rotation is engine-side for window transports (decided, REA-REQ-912):**
  blob cell *i* is physical `DATA_BASE` cell `(START_PTR + i) mod DEPTH`, so
  index `PRETRIG` is the trigger sample and a window consumer does **no**
  host-side rotation. Register-map transports (`jtag`, `axi_lite`) are
  unchanged: they walk `DATA_BASE` by physical address and `REAClient` keeps
  rotating on the host from `START_PTR` (the v0.2 contract). The choice is
  tested on both doors: the reference walker builds the engine-ordered blob
  from each and proves the trigger lands at `PRETRIG`, the planes are
  time-monotonic, and the two blobs are byte-identical.

### The AXI-Stream burst engine (REA-REQ-914, REA-P2.5)

`rr_rea_axis_window` is the first window "truck". Elaborated iff
`G_AXIS_WINDOW` (off by default, so a JTAG-only bring-up build carries no burst
engine and `FEATURES[20]` reads 0). It runs in the register-bus clock domain —
`reg_clk_o`, i.e. the PS AXI clock under `G_REG_IFACE = "external"` — and taps
`DATA_BASE` (DPRAM port B) through a **local read-port arbiter**, not the
register bus: it is a read-only window mover, so it is **not** a second
register-bus master and `REA-REQ-901` still stands (the dual-*control*-door
arbiter remains REA-P3.4). After a capture reaches `STATUS.done` the engine
bursts the exact window blob above on `m_axis_*` (one DPRAM read per cell, the
`ceil(plane_w/32)` beats of that cell paged out of a latched cell register),
`tlast` on the last beat of the last plane, full AXI-Stream back-pressure
(`tdata`/`tlast` held while `tvalid` and not `tready`). The burst is
byte-identical to a `DATA_BASE` walk of the same capture, proven in
`test_rea_axis_window_dump_p2_5` against `rea_window_blob.py`.

**`DATA_BASE` is undefined while a dump is in progress (REA-REQ-916).** The
engine and the register-map `DATA_BASE` decode share the *one* DPRAM read port
(port B) through the local arbiter, and while bursting the engine owns it. A
`DATA_BASE` read issued between `STATUS.done` and the burst's `tlast` therefore
returns **whatever cell the engine is walking, not the addressed cell** — no
wait state, no error, silently. This is not a defect the host can walk into
blind: the host **SHALL NOT** walk `DATA_BASE` while a dump is in flight — it
either consumes the window over the `m_axis_*` transport it selected, or waits
for `tlast` (the burst is one-shot per `STATUS.done`) before reading `DATA_BASE`
over the register door. This matters most in the `jtag` door, where `reg_clk_o`
is `TCK` and `m_axis_tready_i` defaults `'1'`: a `G_AXIS_WINDOW` build there
begins dumping at `TCK` as soon as `done` rises and can overlap an `rr ila`
`DATA_BASE` walk. Giving the register decode priority is **not** the fix — it
would steal the engine's own read mid-cell and corrupt the burst instead; the
contract is "one consumer of the window at a time", stated here rather than left
to a code comment. (A `busy`/`dump-in-progress` status bit is a register-map
*semantic* addition and so would force a `VERSION` bump, REA-REQ-806/913;
deferred with the dual-door arbiter, REA-P3.4.)

### Advertising a window transport (REA-REQ-913)

A **`FEATURES` bit, not a `VERSION` bump**, advertises a burst engine:
`FEATURES[20] = 1` iff the `axi_stream_window` dump engine is elaborated
(a synth-time generic in REA-P2.5, derived like every other `FEATURES`
field — never hand-set); `FEATURES[21]` is reserved for `udp_window`. A host
selects a window transport only when its bit reads 1; a core without the
engine reads 0 there today, through both doors. `VERSION` moves only if the
register map itself gains a register or changes a semantic — a transport that
only moves the existing map or the blob does not bump it (the tier byte stays
odd, REA-REQ-806).

### Hard rules (carried from the strategy)

- No MAC, ARP or TCP stack inside `rr_rea`.
- Do not instantiate JTAG and `external` masters together before REA-P3.4.
- Do not change the frozen map "to make Ethernet easier".
- JTAG `rr ila capture` on the existing demos keeps working.

## Lean profile

A **configuration**, not a variant core: `G_SAMPLE_W = 8`, `G_DEPTH = 512`,
`G_TRIG_CONDS = 1`, `G_NUM_CHAN = 1`, `G_NUM_SOURCE = 1`, `G_TIMESTAMP_W = 0`
(REA-REQ-908). Every vendor wrapper passes `G_TRIG_CONDS` since 1.8.0
(REA-P3.6), so the profile is reachable without instantiating `rr_rea_top`
and a vendor primitive yourself. No logic is conditionally deleted to make it fit — the sample
buffer is already BRAM-inferred and costs no fabric, so the size lever is the
generic set, dominated by the comparator array.

Measured on `xc7z010clg400-1` (Vivado 2024.1): 890 LUT / 1497 FF / 0.5 BRAM,
against 1497 / 2350 / 5.5 for the default configuration. See
[`docs/LEAN_PROFILE.md`](docs/LEAN_PROFILE.md) for the full table, the
first-AW-beat trigger recipe and an instantiation template.

## Out of scope (parked)

| Version | Feature | Backlog | Status |
|--------:|:--------|:--------|:--|
| v0.2 | Host-side `REAClient` (capture protocol ownership) | RTL-P3.276 | **Shipped** |
| v0.2 | Synthetic `sample_clk` anchor (host-side) | RTL-P3.272 v0.1 promise | **Shipped** |
| v0.2 | Cross-domain trigger crossbar (`rr_rea_trig_xbar`) | RTL-P3.266 + (new) | **Shipped** as a block at v0.2; reachable only since ip 1.14.0, when `rr_rea_top` got `trigger_i` (REA-P2.29). See "Cross-core trigger" |
| v0.2 | On-chip sample-clock tick channel (RTL companion to host anchor) | (new) | Parked |
| v0.2 | Edge-detect trigger mode | RTL-P3.263 | **Shipped** as the rising/falling comparator ops (RTL-P3.644..646) |
| v0.3 | Decimation | (new) | **Shipped** |
| v0.3 | Multi-stage trigger sequencer | RTL-P3.265 | **Shipped** in the RTL at v0.15 (REA-P3.7): `G_TRIG_STAGES` 1..4 (default 0 = none) through the top and every wrapper. Host arming is routertl RTL-P2.1400 |
| v0.5 | Write-side source (ISSP-style `SOURCE`) | RTL-P2.837 | **Shipped** |
| v0.4 | Segmented capture | (new) | Parked |
| v0.11 | Storage qualification | REA-P2.7 | **Shipped** |
| v0.13 | TRIG_LATENCY; OVERFLOW covers the trigger latency | REA-T2.6 | **Shipped** |
| v0.5 | Multi-channel mux | (new) | Parked |
| v0.5 | Intel JTAG vendor wrapper (`sld_virtual_jtag`) | RTL-P3.427 | **Shipped** |
| v0.6 | Sample-width ceiling 256 → 1024 + un-ignorable over-ceiling guard | RTL-P2.876/P2.895 | **Shipped** |
| v0.6 | Wide comparator conditions (11-bit `field_lsb`, `wide_cond`) | RTL-P2.876 | **Shipped** |
| v0.7 | Aligned per-sample timestamp capture plane | RTL-T2.123 | **Shipped** |
| —    | Serial comparator O(width²) → near-linear storage redesign | RTL-P2.881 | Parked (silicon resource quantification deferred) |

### v0.1 (host-side) — Synthetic clock anchor channel

Each REA instance gets a virtual `clk_<corename>` channel (e.g.
`clk_ila1`, `clk_ila2`) that the routertl `rr ila capture` bridge
synthesizes on the producer side: the channel is added to the
wave_stream_v1 HELO descriptor and emitted as a 1/0 toggle pattern,
one bit per sample. Zero RTL/JTAG cost — every sample is exactly
one cycle apart by construction, so the pattern is honest. Gives
the user a visual anchor on the RouteWave canvas to see the
sample cadence alongside the captured probes.

### v0.2 — Cross-domain trigger crossbar (rr_rea_trig_xbar)

The design sketch below is the v0.2 plan, kept for history. What is wired is
in "Cross-core trigger" above: `trigger_o` is a toggle, not a pulse;
`trigger_i` is a pulse already on the core's clock (the xbar does the
crossing); there is no shared arm.

When a design has multiple clock domains (e.g., 125 MHz Ethernet,
250 MHz fabric, 100 MHz processor), the user often wants ONE event
in any domain to freeze the capture in ALL domains, so the captured
windows are time-coherent.

Design sketch:
- Each REA instance exposes a 1-cycle `trigger_out` pulse on its
  own sample_clk when its local trigger fires.
- Each REA instance accepts a `trigger_in` strobe (sync'd to its
  sample_clk via two-flop) — when high, behaves as if its local
  comparator fired.
- A small `rr_rea_trig_xbar` module sits between N instances and
  ORs each domain's `trigger_out` into every other domain's
  `trigger_in`, with the necessary CDC syncs.
- One CTRL.arm bit on the JTAG side fans out to all instances'
  arm_pulse — domains arm together.
- `done` reports per-instance; the host SW waits for all to go high.

This pairs naturally with the wave_stream_v1 nanosecond-based
timestamps already used by the routertl `rr ila capture` bridge —
multi-domain rendering on the consumer side falls out for free
once each window has its own (HELO sample_clk_hz, captured ts)
and a coherent trigger fire moment.

### v0.2 (RTL-side) — On-chip sample-clock tick channel

Optional companion to the host-side anchor: add a 1-bit register
that toggles every `sample_clk` cycle and prepend it to the probe
word inside the REA instance, so the *actual* on-chip sample-clock
state is captured per-sample. Costs +1 bit of `SAMPLE_W` and +1 cell
of dpram per entry. Only meaningful when paired with the cross-domain
trigger crossbar above — that's when an on-chip "this clk really did
tick at this moment" anchor starts to add information beyond the
deterministic host-side toggle.

Requirements catalog will land under REA-REQ-400 series in v0.2.
