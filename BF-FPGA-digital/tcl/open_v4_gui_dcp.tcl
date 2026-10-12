# Open v4 routed checkpoint in Vivado GUI. No bitstream. Does not touch ooc_* / ooc_v3_*.
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
set st S2
if {[llength $argv] > 0} { set st [string toupper [lindex $argv 0]] }
if {$st eq "FULL"} {
    set dcp [file join $root vivado ooc_v4_FULL routed.dcp]
} else {
    set dcp [file join $root vivado ooc_v4_S2 routed.dcp]
}
if {![file exists $dcp]} {
    puts "ERROR missing $dcp"
    exit 1
}
open_checkpoint $dcp
puts "V4_GUI_DCP_OPEN $dcp"
puts "Next in GUI: Report Timing Summary / Utilization / Power"
