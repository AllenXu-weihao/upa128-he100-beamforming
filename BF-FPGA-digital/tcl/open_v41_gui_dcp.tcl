# Open v4.1 routed checkpoint in Vivado GUI. No bitstream.
# Does not touch ooc_* / ooc_v3_* / ooc_v4_*.
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
set st S2
if {[llength $argv] > 0} { set st [string toupper [lindex $argv 0]] }
if {$st eq "FULL"} {
    set dcp [file join $root vivado ooc_v41_FULL routed.dcp]
} else {
    set dcp [file join $root vivado ooc_v41_S2 routed.dcp]
}
if {![file exists $dcp]} {
    puts "ERROR missing $dcp"
    exit 1
}
open_checkpoint $dcp
puts "V41_GUI_DCP_OPEN $dcp"
puts "Next in GUI: Report Timing Summary / Utilization / Power"
