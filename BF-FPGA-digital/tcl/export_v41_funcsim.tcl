# Emit post-route functional netlist for v4.1 SAIF. Does not touch ooc_* / ooc_v3_* / ooc_v4_*.
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
set out  [file join $root vivado ooc_v41_FULL]
set dcp [file join $out routed.dcp]
if {![file exists $dcp]} {
    puts "ERROR missing $dcp"
    exit 1
}
puts "EXPORT_FUNCSIM dcp=$dcp"
open_checkpoint $dcp
write_verilog -force -mode funcsim [file join $out bf_top_funcsim.v]
puts "EXPORT_FUNCSIM_DONE [file join $out bf_top_funcsim.v]"
close_design
exit 0
