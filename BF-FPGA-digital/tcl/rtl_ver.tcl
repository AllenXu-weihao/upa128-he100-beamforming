# Switch which RTL tree OOC reads. Only VU13P-3, 100 MHz, no pins.
# rtl-version1 = frozen self-check #1 (same netlist as bf_ooc_100mhz/rtl).
# rtl-version2 = frozen v2 OOC + BFTOP PASS. Do not edit.
# rtl-version3 = S2 throughput; switch this line when simulating/OOC v3.
# rtl-version4 = IMP Top-8/M=3 (frozen: S2 place WNS -7.685). Run tcl/run_v4_ooc.tcl.
# rtl-version4.1 = pipeline tile mux / scan8. Do not switch this line; run tcl/run_v41_ooc.tcl.
set rtl_ver rtl-version2
