-- SPDX-FileCopyrightText: 2026 Daniel J. Mazure
-- SPDX-License-Identifier: MIT
--
-- rr_rea_intel: Intel/Altera JTAG door for rr_rea_top (REA-REQ-966, 967,
-- 969, 975).
--
-- One sld_virtual_jtag node carries the REA data register. The node is a
-- virtual TAP behind the Quartus SLD hub: the hub owns the device TAP, decodes
-- the virtual instruction register (VIR) and drives the virtual_state_* lines
-- of the addressed node only. This wrapper turns those lines into the
-- capture / shift / update strobes that rr_rea_top's TAP decoder expects.
--
-- Node parameters:
--   sld_auto_instance_index = "NO", sld_instance_index = G_CTRL_CHAIN. The
--   host addresses the node by this index (System Console
--   `-instance_index`, openocd VIR address), so Quartus must not renumber it.
--   sld_ir_width = 1. The host shifts user IR 0 before every DR scan; the
--   node has one data register, so ir_in is not decoded (left open) and
--   ir_out reads 0.
--
-- Signal map (Intel Virtual JTAG user guide, "virtual_state_*" ports):
--   tck                -> tck_i      virtual TCK, from altera_reserved_tck
--   tdi                -> tdi_i
--   tdo                <- tdo_o      the DR LSB, combinational inside
--                                    rr_rea_top (REA-T1.1)
--   virtual_state_cdr  -> capture_i  Capture_DR of this node
--   virtual_state_sdr  -> shift_en_i Shift_DR of this node
--   virtual_state_udr  -> update_i   Update_DR of this node
--   '1'                -> sel_i      the hub already gates the states to the
--                                    addressed node
--   '0'                -> arst_i     the node exposes no TAP reset
--
-- The component is declared here, not taken from a vendor package, so the
-- file analyses without Intel libraries. Its ports keep Intel's own names:
-- Quartus binds a component to the megafunction by port name (Error 13870 if
-- a name differs, RTL-T1.15). Only the ports used are declared. The sim mock
-- (sim/cocotb/tests/fixtures/sld_virtual_jtag_mock.vhd) binds to this
-- declaration in `work`.
--
-- Clocking: altera_reserved_tck is declared and its crossings bounded by
-- constraints/rr_rea_scoped.sdc (REA-P2.12). This file adds no constraint.

library ieee;
    use ieee.std_logic_1164.all;

entity rr_rea_intel is  -- rr-lint-disable-line ESA-V-009 REA-P2.35 frozen entity name
    -- Every generic keeps its G_ name (AGENTS.md naming; consumers map them
    -- by name), so ESA-V-016 is waived on each line (REA-P2.35).
    generic (
        G_SAMPLE_W    : positive := 12;  -- rr-lint-disable-line ESA-V-016
        G_DEPTH       : positive := 4096;  -- rr-lint-disable-line ESA-V-016
        G_TIMESTAMP_W : natural  := 32;  -- rr-lint-disable-line ESA-V-016
        G_NUM_CHAN    : positive := 1;  -- rr-lint-disable-line ESA-V-016
        -- RTL-P2.837: write-side source bits.
        G_NUM_SOURCE  : positive := 1;  -- rr-lint-disable-line ESA-V-016
        -- sld_instance_index of the node (1-based).
        G_CTRL_CHAIN  : positive := 1;  -- rr-lint-disable-line ESA-V-016
        -- REA-P2.7: storage-qualifier slots, passed to rr_rea_top (0 = none;
        -- > 0 needs G_TIMESTAMP_W > 0 — REA-REQ-957).
        G_QUAL_CONDS  : natural  := 0;  -- rr-lint-disable-line ESA-V-016
        -- REA-P3.6: comparator-array slots, passed to rr_rea_top (default 4,
        -- rr_rea_top's own default, so existing builds are unchanged). The
        -- lean profile (SPEC "Lean profile") sets 1.
        G_TRIG_CONDS  : positive := 4;  -- rr-lint-disable-line ESA-V-016
        -- REA-P3.7: trigger-sequencer depth 0..4, passed to rr_rea_top
        -- (default 0 = no sequencer, rr_rea_top's own default).
        G_TRIG_STAGES : natural  := 0;  -- rr-lint-disable-line ESA-V-016
        -- REA-P2.20: opt-in 50-bit guarded DR, passed to rr_rea_top (default
        -- false = the frozen 49-bit protocol). For the RTL-P2.901 Arria 10
        -- readback fault; the host must read with the matching guard flag.
        G_DR_GUARD    : boolean  := false;  -- rr-lint-disable-line ESA-V-016
        -- REA-P2.32: boot-time reset-armed capture generics, passed to rr_rea_top.
        G_ARM_AT_RESET     : boolean := false;  -- rr-lint-disable-line ESA-V-016
        G_RESET_PRETRIG    : natural := 0;  -- rr-lint-disable-line ESA-V-016
        G_RESET_POSTTRIG   : natural := 0;  -- rr-lint-disable-line ESA-V-016
        G_RESET_TRIG_MODE  : natural := 0;  -- rr-lint-disable-line ESA-V-016
        G_RESET_TRIG_VALUE : natural := 0;  -- rr-lint-disable-line ESA-V-016
        G_RESET_TRIG_MASK  : natural := 0;  -- rr-lint-disable-line ESA-V-016
        G_RESET_DECIM      : natural := 0;  -- rr-lint-disable-line ESA-V-016
        G_RESET_COND_CFG   : natural := 0;  -- rr-lint-disable-line ESA-V-016
        G_RESET_COND_VAL   : natural := 0;  -- rr-lint-disable-line ESA-V-016
        G_RESET_QUAL_MODE  : natural := 0;  -- rr-lint-disable-line ESA-V-016
        G_RESET_QUAL_CFG   : natural := 0;  -- rr-lint-disable-line ESA-V-016
        G_RESET_QUAL_VAL   : natural := 0  -- rr-lint-disable-line ESA-V-016
    );
    port (
        sample_clk_i  : in  std_logic;
        sample_rst_i  : in  std_logic;
        probe_i    : in  std_logic_vector(G_SAMPLE_W - 1 downto 0);
        -- REA-P3.6: external board-pin trigger (TRIG_MODE ext_en / ext_and),
        -- synchronized inside rr_rea_top. Defaults to '0', so a design that
        -- leaves it unconnected is unchanged. Before 1.8.0 only
        -- rr_rea_xilinx7 had it, so the host could set ext_en on Intel and
        -- nothing reached the core.
        ext_trigger_i : in  std_logic := '0';
        -- RTL-P2.837: write-side source bit(s) — JTAG-writable control lines
        -- into the design (sample_clk_i domain, crossed via rr_rea_sync_word).
        -- Wire so bit=0 holds the gated DUT signal safe; the host raises it
        -- over JTAG (System Console) to release. Reset default = 0. Leave
        -- `open` if unused. The sld_virtual_jtag tck_i <-> sample-clock
        -- crossings are bounded with a datapath-only max delay (half the
        -- faster period), never an async clock group — SPEC.md
        -- "Clock-domain crossings".
        source_o  : out std_logic_vector(G_NUM_SOURCE - 1 downto 0);
        -- REA-P2.29 (REA-REQ-975/976): cross-core trigger. trigger_i is a
        -- 1-cycle pulse synchronous to sample_clk_i (rr_rea_trig_xbar's
        -- pulse_*_o on this core's clock); it triggers an armed core and
        -- does not signal trigger_o. trigger_pulse_o is the local fire as a
        -- 1-cycle pulse; trigger_o stays the toggle the xbar consumes.
        trigger_i       : in  std_logic := '0';
        trigger_pulse_o : out std_logic;
        trigger_o : out std_logic
    );
end entity;

architecture rtl of rr_rea_intel is

    -- Intel Virtual JTAG megafunction, subset of its ports and parameters.
    component sld_virtual_jtag is
        generic (
            sld_auto_instance_index : string  := "NO";  -- rr-lint-disable-line ESA-V-016 Intel name
            sld_instance_index      : integer := 0;  -- rr-lint-disable-line ESA-V-016 Intel name
            sld_ir_width            : integer := 1  -- rr-lint-disable-line ESA-V-016 Intel name
        );
        port (
            tck               : out std_logic;
            tdi               : out std_logic;
            tdo               : in  std_logic;
            virtual_state_cdr : out std_logic;
            virtual_state_sdr : out std_logic;
            virtual_state_udr : out std_logic;
            ir_in             : out std_logic_vector(sld_ir_width - 1 downto 0);
            ir_out            : in  std_logic_vector(sld_ir_width - 1 downto 0)
        );
    end component;

    constant C_VIR_W : positive := 1;

    -- Virtual TAP outputs of the node (tck domain).
    signal vj_tck : std_logic;
    signal vj_tdi : std_logic;
    signal vj_tdo : std_logic;
    signal vj_cdr : std_logic;
    signal vj_sdr : std_logic;
    signal vj_udr : std_logic;

begin

    u_vjtag : sld_virtual_jtag
        generic map (
            sld_auto_instance_index => "NO",
            sld_instance_index      => G_CTRL_CHAIN,
            sld_ir_width            => C_VIR_W
        )
        port map (
            tck               => vj_tck,
            tdi               => vj_tdi,
            tdo               => vj_tdo,
            virtual_state_cdr => vj_cdr,
            virtual_state_sdr => vj_sdr,
            virtual_state_udr => vj_udr,
            ir_in             => open,
            ir_out            => (others => '0')
        );

    u_top : entity work.rr_rea_top
        generic map (
            G_SAMPLE_W         => G_SAMPLE_W,
            G_DEPTH            => G_DEPTH,
            G_TIMESTAMP_W      => G_TIMESTAMP_W,
            G_NUM_CHAN         => G_NUM_CHAN,
            G_TRIG_CONDS       => G_TRIG_CONDS,
            G_NUM_SOURCE       => G_NUM_SOURCE,
            G_QUAL_CONDS       => G_QUAL_CONDS,
            G_TRIG_STAGES      => G_TRIG_STAGES,
            G_DR_GUARD         => G_DR_GUARD,
            G_ARM_AT_RESET     => G_ARM_AT_RESET,
            G_RESET_PRETRIG    => G_RESET_PRETRIG,
            G_RESET_POSTTRIG   => G_RESET_POSTTRIG,
            G_RESET_TRIG_MODE  => G_RESET_TRIG_MODE,
            G_RESET_TRIG_VALUE => G_RESET_TRIG_VALUE,
            G_RESET_TRIG_MASK  => G_RESET_TRIG_MASK,
            G_RESET_DECIM      => G_RESET_DECIM,
            G_RESET_COND_CFG   => G_RESET_COND_CFG,
            G_RESET_COND_VAL   => G_RESET_COND_VAL,
            G_RESET_QUAL_MODE  => G_RESET_QUAL_MODE,
            G_RESET_QUAL_CFG   => G_RESET_QUAL_CFG,
            G_RESET_QUAL_VAL   => G_RESET_QUAL_VAL
        )
        port map (
            sample_clk_i    => sample_clk_i,
            sample_rst_i    => sample_rst_i,
            probe_i         => probe_i,
            source_o        => source_o,
            ext_trigger_i   => ext_trigger_i,
            trigger_i       => trigger_i,
            trigger_o       => trigger_o,
            trigger_pulse_o => trigger_pulse_o,
            arst_i          => '0',
            tck_i           => vj_tck,
            tdi_i           => vj_tdi,
            tdo_o           => vj_tdo,
            capture_i       => vj_cdr,
            shift_en_i      => vj_sdr,
            update_i        => vj_udr,
            sel_i           => '1',
            reg_rdata_o     => open,
            m_axis_tdata_o  => open,
            m_axis_tvalid_o => open,
            m_axis_tlast_o  => open
        );

end architecture;
