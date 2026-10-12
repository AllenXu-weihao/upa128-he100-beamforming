# Open v3 FULL routed checkpoint in Vivado GUI. No bitstream. Does not touch ooc_*.
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
set dcp [file join $root vivado ooc_v3_FULL routed.dcp]
if {![file exists $dcp]} {
    puts "ERROR missing $dcp"
    exit 1
}
open_checkpoint $dcp
puts "V3_GUI_DCP_OPEN $dcp"
puts "Next in GUI: Report Timing Summary / Utilization / Power"
puts "SAIF: read_saif -strip_path tb_bf_top/dut [file join $root sim saif_v3 full_impl.saif]"
