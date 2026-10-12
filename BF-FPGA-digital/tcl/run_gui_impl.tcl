# Project-mode OOC synth+impl for GUI xpr. Does NOT write bitstream.
# Reports go to vivado/gui_v2_full/reports/  (does not overwrite ooc_FULL).
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
set xpr  [file join $root vivado gui_v2_full bf_v2_ooc.xpr]
set out  [file join $root vivado gui_v2_full reports]
file mkdir $out

if {![file exists $xpr]} {
    puts "ERROR missing $xpr — run tcl/create_gui_project.tcl first"
    exit 1
}

open_project $xpr
set_property -name {STEPS.SYNTH_DESIGN.ARGS.MORE OPTIONS} -value {-mode out_of_context} -objects [get_runs synth_1]

puts "=============================================================="
puts " GUI SYNTH START  top=bf_top  OOC 100 MHz"
puts "=============================================================="
reset_run synth_1
launch_runs synth_1 -jobs 8
wait_on_run synth_1
if {[get_property STATUS [get_runs synth_1]] ne "synth_design Complete!"} {
    puts "STAGE GUI SYNTH ERROR status=[get_property STATUS [get_runs synth_1]]"
    close_project
    exit 1
}
puts "STAGE GUI SYNTH DONE"

puts "=============================================================="
puts " GUI IMPL START"
puts "=============================================================="
reset_run impl_1
launch_runs impl_1 -jobs 8
wait_on_run impl_1
set st [get_property STATUS [get_runs impl_1]]
puts "impl status=$st"
if {![string match "*Complete*" $st]} {
    puts "STAGE GUI IMPL ERROR status=$st"
    close_project
    exit 1
}

open_run impl_1
report_utilization    -file [file join $out util.rpt]
report_timing_summary -file [file join $out timing.rpt]
report_power          -file [file join $out power.rpt]
set wns NA
set tp [get_timing_paths -setup -max_paths 1]
if {[llength $tp]} { set wns [format %.3f [get_property SLACK $tp]] }
puts "STAGE GUI IMPL DONE status=PASS wns=$wns"
puts "Reports in $out"
close_project
exit 0
