# SPDX-FileCopyrightText: 2026 Daniel J. Mazure
# SPDX-License-Identifier: MIT
#
# REA-P3.20 mutant — NEVER used by a passing run.
#
# A JtagTapMaster that shifts one bit short on every DR scan: one Shift-DR TCK
# cycle is dropped, the TMS path stays legal (Capture-DR, Shift-DR x (n-1),
# Exit1-DR, Update-DR), so the strict JtagTapMonitor sees a well-formed scan
# and only the bench's own register checks can notice the wrong DR length.
#
# Selected by test_rea_jtag_microchip.py through
#   REA_JTAG_TAP_MASTER_SRC=mutants/jtag_tap_master_drop_dr_tck.py
# Both of its tests must go RED under it (REA-P3.20 done-when 2).

from rr_cocotb_tb.drivers.jtag import JtagTapMaster as _RealJtagTapMaster


class JtagTapMaster(_RealJtagTapMaster):
    async def shift_dr(self, value, length, **kwargs):
        return await super().shift_dr(value, int(length) - 1, **kwargs)
