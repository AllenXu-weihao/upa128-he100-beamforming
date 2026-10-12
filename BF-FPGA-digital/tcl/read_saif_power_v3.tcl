# Read SAIF onto v3 checkpoint. Default FULL uses impl-netlist SAIF.
# Usage: vivado -mode batch -source tcl/read_saif_power_v3.tcl -tclargs FULL
#        vivado ... -tclargs FULL rtl     (RTL SAIF full.saif)
#        vivado ... -tclargs S2
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
set st   [string toupper [lindex $argv 0]]
set kind [string tolower [lindex $argv 1]]
if {$st eq ""} { set st FULL }

if {$st eq "S2"} {
    set oocdir ooc_v3_S2
    set strip  tb_s2_kernel/dut
    set saifname s2.saif
} elseif {$st eq "FULL"} {
    set oocdir ooc_v3_FULL
    set strip  tb_bf_top/dut
    if {$kind eq "rtl"} {
        set saifname full.saif
    } else {
        set saifname full_impl.saif
    }
} else {
    puts "ERROR use S2 or FULL"
    exit 1
}

set out  [file join $root vivado $oocdir]
set saif [file join $root sim saif_v3 $saifname]
set dcp ""
foreach cand {routed.dcp route.dcp place.dcp} {
    set p [file join $out $cand]
    if {[file exists $p]} { set dcp $p; break }
}
if {$dcp eq ""} { puts "ERROR missing checkpoint in $out"; exit 1 }
if {![file exists $saif]} { puts "ERROR missing $saif"; exit 1 }

puts "SAIF_READ dcp=$dcp saif=$saif strip=$strip"
open_checkpoint $dcp
# 2018.3: only one -file. Hierarchy goes into the same report.
if {[catch {read_saif -strip_path $strip $saif} err]} {
    puts "ERROR read_saif $err"
    close_design
    exit 1
}
set tag [expr {$kind eq "rtl" ? "rtl" : "impl"}]
if {$st eq "S2"} { set tag rtl }
set rpt [file join $out power_saif_${tag}.rpt]
# 2018.3 rejects -hierarchical together with -file (Common 17-165).
report_power -file $rpt
if {$st eq "FULL" && $tag eq "impl"} {
    file copy -force $rpt [file join $out power_saif.rpt]
}
puts "SAIF_POWER_DONE_V3 stage=$st tag=$tag file=$rpt"
close_design
exit 0
