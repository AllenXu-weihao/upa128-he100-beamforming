# Full chip S1+S2+S3 OOC @ 100 MHz (no IOB). y buses stay internal.
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
source [file join $root tcl rtl_ver.tcl]
set part xcvu13p-fhga2104-3-e
set rtl  [file join $root $rtl_ver]
set xdc  [file join $root constr ooc_clk_100mhz.xdc]
set out  [file join $root vivado ooc_FULL]
file mkdir $out
file mkdir [file join $root logs]

puts "=============================================================="
puts " RTL=$rtl_ver"
puts " STAGE FULL OOC START  top=bf_top"
puts "=============================================================="

set files [list \
    [file join $rtl bf_addtree8.v] \
    [file join $rtl bf_cmac_pe.v] \
    [file join $rtl bf_hf_core.v] \
    [file join $rtl bf_s1_kernel.v] \
    [file join $rtl bf_power_est.v] \
    [file join $rtl bf_slnr_div.v] \
    [file join $rtl bf_s6_select.v] \
    [file join $rtl bf_s2_kernel.v] \
    [file join $rtl bf_stage3_beamform.v] \
    [file join $rtl bf_s3_kernel.v] \
    [file join $rtl bf_top.v]]

set t0 [clock seconds]
set_part $part
foreach f $files { read_verilog $f }
read_xdc $xdc
synth_design -top bf_top -part $part -mode out_of_context -include_dirs $rtl
opt_design
place_design
route_design
write_checkpoint -force [file join $out routed.dcp]
report_utilization    -file [file join $out util.rpt]
report_timing_summary -file [file join $out timing.rpt]
report_power          -file [file join $out power.rpt]
set dt [expr {[clock seconds] - $t0}]
set wns NA
set tp [get_timing_paths -setup -max_paths 1]
if {[llength $tp]} { set wns [format %.3f [get_property SLACK $tp]] }
puts "STAGE FULL OOC DONE status=PASS wns=$wns time=${dt}s"
puts "OOC ALL DONE"
exit 0
