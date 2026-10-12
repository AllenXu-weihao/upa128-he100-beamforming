# Read SAIF onto v4.1 FULL checkpoint. 2018.3: only one -file.
# Usage: vivado -mode batch -source tcl/read_saif_power_v41.tcl
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
set out  [file join $root vivado ooc_v41_FULL]
set dcp  [file join $out routed.dcp]
set saif [file join $root sim saif_v41 full_impl.saif]
set strip tb_bf_top/dut
if {![file exists $dcp]} { puts "ERROR missing $dcp"; exit 1 }
if {![file exists $saif]} { puts "ERROR missing $saif"; exit 1 }
puts "SAIF_READ dcp=$dcp saif=$saif strip=$strip"
open_checkpoint $dcp
if {[catch {read_saif -strip_path $strip $saif} err]} {
    puts "ERROR read_saif $err"
    close_design
    exit 1
}
set rpt [file join $out power_saif_impl.rpt]
report_power -file $rpt
file copy -force $rpt [file join $out power_saif.rpt]
puts "SAIF_POWER_DONE_V41 file=$rpt"
close_design
exit 0
