# rr_rea — RouteRTL Embedded Analyzer (REA)

Vendor-portable on-chip logic analyzer IP, JTAG-attached. VHDL, MIT-licensed.
This repository is the public home of the `routertl/rea` package on
[registry.routertl.dev](https://registry.routertl.dev).

## What it is

- Sliding-window capture from reset deassertion (no uninitialized pre-trigger
  cells), value/mask + mixed-op comparator-array triggers (`==` `!=` `<` `>`
  rising/falling), an external board-pin trigger, decimation, write-side SOURCE,
  and a content-fingerprint identity block (`VERSION` / `FEATURES` /
  `BUILD_ID`).
- **Multi-stage sequencer triggers** (v0.15, `G_TRIG_STAGES` 1..4, default 0 =
  none): fire only
  after up to four patterns appear in order, each with an optional match count.
  The RTL and register window are in place (REA-P3.7); arming it from `rr ila`
  needs routertl RTL-P2.1400.
- **Force trigger** (v0.17, REA-P2.28): `CTRL` bit[2] makes an armed core
  that is still waiting on its pattern trigger on the sample present when the
  command lands, the Vivado ILA "Run Trigger Immediate". `PRETRIG`/`POSTTRIG`
  still frame the window and `STATUS` bit[9] says the capture was forced.
  Forcing an idle, triggered or done core does nothing. See `SPEC.md` "Force
  trigger".
- **Pretrigger hold-off** (v0.21, ip 1.16.0, REA-P2.37, default ON): an armed
  core's trigger-condition matcher takes no trigger until `PRETRIG` samples
  have been stored since the arm, so a pattern, edge, array, sequencer or
  external-pin capture always holds the pre-trigger history you asked for. A
  matcher condition or a `trigger_i` pulse in the fill is ignored. A
  `CTRL[2]` force and a `G_ARM_AT_RESET` boot event bypass it: they trigger
  when they arrive, and `PRETRIG_VALID` reports a shorter window.
  `TRIG_MODE` bit[9] = 1 turns it off. See `SPEC.md` "Pretrigger hold-off".
- **Cross-core trigger** (ip 1.14.0, REA-P2.29): one core's trigger freezes
  another core on another clock in the same capture. Wire A's `trigger_o`
  (a toggle) through `rr_rea_trig_xbar` to B's `trigger_i` (a 1-cycle pulse on
  B's clock), and the reverse. `trigger_pulse_o` is the same local fire as a
  1-cycle pulse. On every vendor wrapper. See `SPEC.md` "Cross-core trigger".
- **Boot-time reset-armed capture** (v0.19, ip 1.15.0, `G_ARM_AT_RESET => true` +
  `G_RESET_*`, REA-P2.32): bring the core out of `sample_rst_i` already armed
  with a synthesis-time window, trigger, decimation and qualifier configuration
  so a boot transition before the host attaches is captured and held in the
  frozen window with zero host writes. `STATUS` bit[10] (`armed_at_reset`)
  reports that the core was armed at reset (sticky across the boot capture until
  a host `CTRL` arm or reset clears it), the selftest fill FSM refuses a
  fill while the reset-armed capture is waiting or holding its window, and the
  boot capture reads `CAPTURE_EPOCH` 1. On every vendor wrapper. The `rr ila`
  side (descriptor key, read without re-arm) is routertl RTL-P2.2187; until it
  lands, `rr ila capture` re-arms and discards a boot capture. Since ip 1.15.2
  (REA-P2.33) a build whose reset trigger fires on every sample (the all-zero
  `G_RESET_*` defaults are one) fails elaboration, and a boot capture is proven
  readable through `rr_rea_axi4lite` with AXI reads only, also when the PS held
  the AXI reset during the boot. See `SPEC.md` "Boot-time reset-armed capture".
- **Storage qualification** (v0.11, `G_QUAL_CONDS > 0`): store a sample only
  when a qualifier holds, so a 4096-deep window holds 4096 bus *events* spread
  over seconds instead of 82 us of idle cycles at 50 MHz. The qualifier uses
  the comparator-array slot encoding (EQ/NE/RISE/FALL on a probe field, AND or
  OR across slots), and the timestamp plane (mandatory with a qualifier) places
  each stored event in time. Off by default; with `G_QUAL_CONDS = 0` the core
  is the v0.9 analyzer bit for bit. See `SPEC.md` "Storage qualification".
- Vendor JTAG wrappers for Xilinx 7-series (`rr_rea_jtag_xilinx7`, BSCANE2),
  Intel/Altera (`rr_rea_jtag_intel`, `sld_virtual_jtag`) and Microchip
  PolarFire / PolarFire SoC (`rr_rea_jtag_microchip`, UJTAG), selected
  per-vendor by the package manifest. What is proven on silicon, per family,
  is in the support matrix below.
- Host side lives in the [RouteRTL](https://pypi.org/project/routertl/) SDK:
  `rr ila capture --core <name>`, `rr ila identity`, RouteWave wave viewer.

## Use it

```bash
pip install routertl
rr pkg add routertl/rea      # in your project directory
```

The manifest carries an `ip.yml build.hooks` contract: the consumer build
auto-generates `rr_rea_build_id_pkg.vhd` (a hash of the declared sources) into
your project's `generated/` dir and places it in library `rr_rea` — no manual
wiring. See `SPEC.md` for the register map and integration contract.

## Support by FPGA family (REA-P3.9)

What has been captured on silicon, per family. The authoritative table,
with the witness details and what each gap means, is `SPEC.md` "Per-family
support matrix". The four bench families are witnessed on rr-rea 1.9.0
(REA-P2.14), and the 1.10.0 sequencer on a Zybo Classic (REA-P2.16). Two cores on one
UltraScale+ device work since routertl `5c3b01e9b` (RTL-P2.1383).

<!-- rea-support-matrix:begin -->
| Family | Status | Evidence | rr-rea witnessed | Open gaps |
|---|---|---|---|---|
| Xilinx 7-series | parity | RTL-P2.1097, REA-P2.14, REA-P2.16 | 1.9.0 | — |
| Xilinx UltraScale+ | parity | RTL-P2.1097, OPN-P2.20, REA-P2.14, RTL-P2.1383 | 1.9.0 | — |
| Intel Agilex 5 | works-with-gaps | RTL-P2.1097, REA-P2.14 | 1.9.0 | RTL-P3.1528, RTL-P2.1407 |
| Intel Arria 10 | blocked | RTL-P3.427, RTL-P1.96, RTL-P2.901 | 1.10.1 | RTL-P2.901, RTL-P3.1528, RTL-P3.1895 |
| Intel Cyclone V | untested | — | — | — |
| Microchip PolarFire | untested | — | — | — |
| Microchip PolarFire SoC | works-with-gaps | DS-P2.132, DS-P2.128, REA-P2.14 | 1.9.0 | RTL-P2.1278 |
<!-- rea-support-matrix:end -->

## Status of storage qualification (REA-P2.7)

| Proven | How |
|---|---|
| Qualification off is the v0.9 analyzer, cycle for cycle | 30 000-cycle lockstep against a frozen copy of the v0.9 FSM (`test_rea_storage_qual_p2_7`) |
| Qualifier ops, AND/OR, empty and unsupported slots, arm-time latching | per-cycle model check on `dpram_we_o` |
| Sparse events fill the window; trigger position, `PRETRIG_VALID`, decimation | 1-in-~1000-cycle events, FSM and full JTAG top |
| Timestamps carry the real gaps between stored events | JTAG top, testbench-measured cycles |
| Illegal builds (qualifier without timestamps, > 15 slots) halt elaboration | nvc elaboration test |
| 14 RTL mutations each turn the suite red | mutation battery (recorded in the landing notes) |

Not yet proven: silicon (the rr-openpiton KV260 UART capture is the first
field case). Host support landed in the RouteRTL SDK with RTL-P2.1373
(routertl `a9013711`, 2026-09-25): `rr ila capture --qualify` /
`--qualify-any`, `storage_qualifier:` in `debug/*.yml`, and CSV/VCD exports
placed by timestamp. The live RouteWave view still places samples by index
(RTL-P2.1385). Resources: the qualifier is `G_QUAL_CONDS` equality/edge reducers
over the probe plus `G_QUAL_CONDS x (2 x G_SAMPLE_W + 5)` config flops and
their synchronizers; no RAM, no DSP.

**Cost and Fmax per configuration** (LUT, FF, BRAM tiles and routed Fmax for
five build points from 8 x 1K to 256 x 8K, and the BRAM aspect-ratio rule
that predicts them) are in SPEC "Resources and Fmax per configuration". The
contract (`technical:` in requirements.yml) caps the default elaboration.

## For agents

`AGENTS.md` opens with a capability summary: what REA can and cannot do,
which generic enables what, the constraints it ships, and the open defects to
design around. `SPEC.md` is the contract behind every line of it.

## Verify

Contract-first: every requirement in `requirements.yml` is exercised by a
tagged cocotb test under `sim/cocotb/tests/` (run via `rr sim run <test>`
from a checkout; `rr sim coverage-map` enforces the REQ↔test mapping).

## License

MIT — see `LICENSE`. The RouteRTL SDK itself is separately licensed.
