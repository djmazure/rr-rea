<!-- rr:fdd v1 ip=rr_rea_intel -->
# rr_rea_intel — Firmware Design Document

Facts verified against `d436a23` on 2026-11-27.

<!-- rr:fdd:generated:begin -->
<!-- rr:fdd:inputs sha256:c2a7ec68388c1f58 -->
<!-- rr:fdd:projection v3 -->
> Machine-owned block — scaffolded by `rr fdd init`, refreshed by
> `rr fdd generate`. Do not edit inside the markers;
> edit the canonical declarative files it references. FDD state is
> documentation completeness only — never behavioral proof.

**IP:** `rr_rea_intel` v0.1

## Canonical References

- **Requirements** — `requirements.yml`: none declared
- **Interfaces** — `requirements.yml` port_contract:
  - none declared
  - _contract_: declared here from the contract — not proof the HDL matches; verify with `rr sim contract-check`
- **Registers** — none declared
- **Dependencies** — no `ip.yml`: none declared
- **Decisions** — no `decisions.yml`

## Requirements

none declared

## Register Map

none declared

## Block Diagram

```mermaid
graph TD
  rr_rea_intel["rr_rea_intel"]
```

## Decision Index

none declared
<!-- rr:fdd:generated:end -->

## Overview

`rr_rea_intel` (`rtl/rr_rea_jtag_intel.vhd`) is the Intel/Altera JTAG door
of REA: one `sld_virtual_jtag` node in front of `rr_rea_top`. The behavioural
contract of the core is the root `requirements.yml` (ip `rr_rea_top`) and the
root `FDD.md`. This contract only declares the two inputs of the core instance
`u_top` that the wrapper ties to a constant, so `rr linting` (RTL-P2.1423) can
tell them from a forgotten connection (REA-P2.35).

## Theory of Operation

The Quartus SLD hub owns the device TAP, decodes the virtual instruction
register and drives `virtual_state_cdr`, `virtual_state_sdr` and
`virtual_state_udr` of the addressed node only. The wrapper connects them to
`capture_i`, `shift_en_i` and `update_i` of `rr_rea_top`, and the node's `tck`,
`tdi` and `tdo` to `tck_i`, `tdi_i` and `tdo_o`.

| `u_top` input | Tied to | Reason |
|---|---|---|
| `sel_i` | `'1'` | The node has no select output; the hub gates the state strobes. |
| `arst_i` | `'0'` | The node has no TAP reset output. |

Timing of the `altera_reserved_tck` crossings is set by
`constraints/rr_rea_scoped.sdc` (REA-P2.12).

## Architecture

Two instances: `u_vjtag` (`sld_virtual_jtag`, `sld_instance_index` =
`G_CTRL_CHAIN`, auto index off, 1-bit user IR) and `u_top` (`rr_rea_top`). The
component is declared in the file with Intel's port names, so it analyses
without Intel libraries and Quartus binds it by name (RTL-T1.15). The entity
name, generics and ports are frozen: consumers instantiate it by name.
