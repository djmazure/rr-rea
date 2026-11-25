# rr_rea_xilinx7_scoped.xdc: REA-P2.19, REA-P2.34. Applied `read_xdc -ref
# rr_rea_xilinx7` (an ip.yml {path, ref} entry, RTL-P2.1532), so every get_*
# resolves inside the BSCANE2 wrapper wherever the consumer instantiates it. A
# Xilinx design that does not use this wrapper (e.g. the AXI-Lite variant) has
# no rr_rea_xilinx7 module: Vivado then skips the file with CRITICAL WARNING
# [Designutils 20-1281] and the build continues.
#
# It must be read AFTER rr_rea_scoped.xdc (ip.yml lists that file first): the
# clock it names below is the one rr_rea_scoped.xdc creates on u_top/tck_i.
#
# Vivado models BSCANE2 differently per family, so the JTAG clock sits on a
# different pin (measured, Vivado 2024.1, routed rea_source_demo, 2026-11-25):
#
#   7-series      BSCANE2 is not sequential (IS_SEQUENTIAL 0). Its
#                 CAPTURE/SHIFT/UPDATE/SEL/TDI/TMS outputs are unclocked
#                 startpoints (Slack inf, Path Group (none); REA-P2.19
#                 baseline). The JTAG clock is the one rr_rea_scoped.xdc puts
#                 on u_top/tck_i, which BSCANE2 TCK drives. Those six outputs
#                 change on TCK, so each path from them is bounded at half the
#                 TCK period (REA-P2.22 connected TMS for the tap_tms mirror).
#   UltraScale+   BSCANE2 is sequential (IS_SEQUENTIAL 1, xck26). The same
#                 outputs are clock-to-Q arcs of the hidden pin INTERNAL_TCK,
#                 and INTERNAL_TCK -> TCK is a combinational arc. With no clock
#                 on INTERNAL_TCK, check_timing no_clock lists that pin and 130
#                 paths into the tck_i registers are untimed (REA-P2.34; the
#                 RTL-P2.1382 signoff gate refuses the build). The 7-series
#                 bound is wrong there too: -from a pin that is not a
#                 startpoint raises CRITICAL WARNING [Constraints 18-515] six
#                 times and cuts each path into a datapath-only segment.
#
# So the JTAG clock is re-declared at INTERNAL_TCK on UltraScale+, under the
# NAME and PERIOD of the tck_i clock. Vivado then overwrites that clock (one
# clock, not two), and it propagates INTERNAL_TCK -> TCK -> BUFG -> tck_i: the
# BSCANE2 outputs and the tck_i registers are one domain, and the paths between
# them are timed by that clock (fall launch, rise capture, 16.667 ns). Two
# clocks of the same period would be "No Common Clock, Timed (unsafe)".
#
# XDC accepts no `if` (Designutils 20-1307), so each command takes its objects
# from an expr ternary on IS_SEQUENTIAL, which is {} on the family it does not
# apply to. The command is -quiet ONLY so that this {} is a no-op: Vivado
# rejects an empty object list with [Vivado 12-4739] (measured). The get_pins
# inside the branch that applies is NOT -quiet, so a pin missing on that family
# still raises [Vivado 12-508]: the constraint cannot drop silently.
set rr_rea_bscan_seq [get_property IS_SEQUENTIAL [get_cells u_bscane2]]

# 7-series: bound the unclocked BSCANE2 outputs (REA-P2.19).
set rr_rea_bscan_out [expr {$rr_rea_bscan_seq == 1 ? {} : [get_pins {u_bscane2/CAPTURE u_bscane2/SHIFT u_bscane2/UPDATE u_bscane2/SEL u_bscane2/TDI u_bscane2/TMS}]}]
set_max_delay -quiet -datapath_only 16.667 -from $rr_rea_bscan_out

# UltraScale+: the JTAG clock on INTERNAL_TCK, the same clock as tck_i (REA-P2.34).
set rr_rea_tck_clk [get_clocks -of_objects [get_pins u_top/tck_i]]
set rr_rea_tck_src [expr {$rr_rea_bscan_seq == 1 ? [get_pins u_bscane2/INTERNAL_TCK] : {}}]
create_clock -quiet -name $rr_rea_tck_clk -period [get_property PERIOD $rr_rea_tck_clk] $rr_rea_tck_src
