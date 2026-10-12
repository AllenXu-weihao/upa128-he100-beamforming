# Emit post-route functional netlist for SAIF. Does not touch ooc_S1|S2|S3|FULL.
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
set out  [file join $root vivado ooc_v3_FULL]
set dcp ""
foreach cand {routed.dcp route.dcp place.dcp} {
    set p [file join $out $cand]
    if {[file exists $p]} { set dcp $p; break }
}
if {$dcp eq ""} {
    puts "ERROR no checkpoint in $out"
    exit 1
}
puts "EXPORT_FUNCSIM dcp=$dcp"
open_checkpoint $dcp
write_verilog -force -mode funcsim [file join $out bf_top_funcsim.v]
puts "EXPORT_FUNCSIM_DONE [file join $out bf_top_funcsim.v]"
close_design
exit 0
