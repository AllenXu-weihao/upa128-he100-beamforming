# S2 only, same non-project OOC as run_all_ooc.tcl. Version2 after s6c width fix.
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
source [file join $root tcl rtl_ver.tcl]
set part xcvu13p-fhga2104-3-e
set rtl  [file join $root $rtl_ver]
set xdc  [file join $root constr ooc_clk_100mhz.xdc]
set out  [file join $root vivado ooc_S2]
file mkdir $out
file mkdir [file join $root logs]

puts "=============================================================="
puts " RTL=$rtl_ver"
puts " STAGE S2 OOC START  top=bf_s2_kernel"
puts "=============================================================="

set files [list \
    [file join $rtl bf_power_est.v] \
    [file join $rtl bf_slnr_div.v] \
    [file join $rtl bf_s6_select.v] \
    [file join $rtl bf_s2_kernel.v]]

set t0 [clock seconds]
set_part $part
foreach f $files { read_verilog $f }
read_xdc $xdc
synth_design -top bf_s2_kernel -part $part -mode out_of_context -include_dirs $rtl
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
puts "STAGE S2 OOC DONE status=PASS wns=$wns time=${dt}s"
puts "OOC ALL DONE"
exit 0
