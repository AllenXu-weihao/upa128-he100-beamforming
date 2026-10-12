# Read RTL/xsim SAIF onto a routed OOC checkpoint. Vivado 2018.3.
# Usage: vivado -mode batch -source tcl/read_saif_power.tcl -tclargs S2
# Args: S1 | S2 | S3 | FULL
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
set st [string toupper [lindex $argv 0]]
if {$st eq ""} { set st S2 }

array set map {
    S1 {ooc_S1 tb_s1_kernel/dut s1.saif}
    S2 {ooc_S2 tb_s2_kernel/dut s2.saif}
    S3 {ooc_S3 tb_s3_kernel/dut s3.saif}
    FULL {ooc_FULL tb_bf_top/dut full.saif}
}
if {![info exists map($st)]} {
    puts "ERROR unknown stage $st"
    exit 1
}
lassign $map($st) oocdir strip saifname
set dcp  [file join $root vivado $oocdir routed.dcp]
set saif [file join $root sim saif $saifname]
set out  [file join $root vivado $oocdir]
if {![file exists $dcp]}  { puts "ERROR missing $dcp";  exit 1 }
if {![file exists $saif]} { puts "ERROR missing $saif"; exit 1 }

open_checkpoint $dcp
read_saif -strip_path $strip $saif
report_power -file [file join $out power_saif.rpt]
report_power -hierarchical -file [file join $out power_saif_hier.rpt]
puts "SAIF_POWER_DONE stage=$st saif=$saif"
puts " report [file join $out power_saif.rpt]"
close_design
exit 0
