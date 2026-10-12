# Vivado 2018.3: Stage-2 kernel OOC synth+impl+timing+vectorless power.
# Functional sim + SAIF is a second step (see README).
set root [file normalize [file join [file dirname [info script]] ..]]
source [file join $root tcl rtl_ver.tcl]
set part xcvu13p-fhga2104-3-e
set top  bf_s2_kernel
set out  [file join $root vivado ooc_s2]
file mkdir $out

create_project -force s2_ooc [file join $out proj] -part $part
add_files -norecurse [glob [file join $root $rtl_ver *.v] [file join $root $rtl_ver *.vh]]
set_property include_dirs [list [file join $root $rtl_ver]] [current_fileset]
add_files -fileset constrs_1 -norecurse [file join $root constr ooc_clk_100mhz.xdc]
set_property top $top [current_fileset]
update_compile_order -fileset sources_1

synth_design -top $top -part $part -mode out_of_context
opt_design
place_design
route_design

write_checkpoint -force [file join $out s2_routed.dcp]
report_utilization    -file [file join $out s2_util.rpt]
report_timing_summary -file [file join $out s2_timing.rpt]
report_power          -file [file join $out s2_power_vectorless.rpt]
report_clock_utilization -file [file join $out s2_clock.rpt]

puts "OOC reports in $out"
puts "Energy: E = P_avg * N_cycles / 100e6   (N_cycles from sim log)"
close_project
