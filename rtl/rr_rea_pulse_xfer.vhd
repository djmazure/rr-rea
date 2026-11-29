-- SPDX-FileCopyrightText: 2026 Daniel J. Mazure
-- SPDX-License-Identifier: MIT
--
-- rr_rea_pulse_xfer — toggle-pulse-coupled clock-domain crossing for the REA IP.
--
-- Source side flips a bit on each pulse; dest side two-flop-syncs the toggle
-- and edge-detects to produce a single-cycle pulse. Survives arbitrary
-- clock-ratio sampling. Pinned by REA-REQ-021 (requirements/cdc_pulse_xfer.yml).
--
-- Its own file since REA-P3.19 (it was the second entity of rr_rea_cdc.vhd):
-- rr reads the FIRST entity of a pinned hdl_file, so the block contract could
-- not be checked against this entity while it shared a file. The logic and the
-- attributes are unchanged. The synchronizer recognition each vendor reports
-- for it is the one measured for rr_rea_sync_word, in rr_rea_cdc.vhd.

library ieee;
    use ieee.std_logic_1164.all;

entity rr_rea_pulse_xfer is
    port (
        src_toggle_i : in  std_logic;     -- toggle level on src_clk
                                        -- (caller flips it on each event)
        dst_clk_i    : in  std_logic;
        dst_rst_i    : in  std_logic;
        dst_pulse_o  : out std_logic      -- 1-cycle pulse on dst_clk_i
                                        -- per source-side toggle edge
    );
end entity;

architecture rtl of rr_rea_pulse_xfer is
    signal s1, s2, s3 : std_logic := '0';
    -- Same attributes, same measured recognition as rr_rea_sync_word.
    attribute ASYNC_REG : string;
    attribute ASYNC_REG of s1 : signal is "TRUE";
    attribute ASYNC_REG of s2 : signal is "TRUE";
    attribute syn_safe_cdc : boolean;
    attribute syn_safe_cdc of s1 : signal is true;
begin
    -- Destination: two-flop sync the toggle level, then one extra
    -- register for edge detect. Pulse out for one dst_clk_i per
    -- transition of the source toggle.
    process (dst_clk_i, dst_rst_i)
    begin
        if dst_rst_i = '1' then
            s1 <= '0'; s2 <= '0'; s3 <= '0';
        elsif rising_edge(dst_clk_i) then
            s1 <= src_toggle_i;
            s2 <= s1;
            s3 <= s2;
        end if;
    end process;

    dst_pulse_o <= s2 xor s3;
end architecture;
