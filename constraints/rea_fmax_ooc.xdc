# REA-P2.9 — out-of-context Fmax characterization of rr_rea_top.
#
# Measurement constraint for the targets/util_*.yml points, NOT a board
# constraint: it has no pinout. sample_clk_i is the probed design's clock and
# the one a high-speed integration cares about, so it gets a deliberately
# aggressive period (400 MHz); Fmax = 1000 / (period - WNS) from the routed
# timing summary. The JTAG and register-interface clocks are slow in every
# real integration and only need to be timed, not pushed.
#
# CDC: nothing here. The crossings and the TCK clock come from REA's SHIPPED
# constraint, constraints/rr_rea_scoped.xdc (REA-P2.8), so this measurement
# uses exactly what a consumer gets. It is read after this file
# (alphabetical), once the sample clock exists for its derived bound (it finds
# the clock through its port, not by name).
#
# REA-P2.44: the clock is NAMED sample_clk_i because requirements.yml
# technical.clocks names it so, and rr judges the fmax floor against the clock
# STA reports under exactly that name. Under the old name, sample_clk, every
# OOC impl was refused after routing: "STA timed no clock named sample_clk_i".
# sim/cocotb/tests/test_rea_technical_clocks_named_p2_44.py keeps the two
# names together.
create_clock -name sample_clk_i -period 2.500 [get_ports sample_clk_i]
