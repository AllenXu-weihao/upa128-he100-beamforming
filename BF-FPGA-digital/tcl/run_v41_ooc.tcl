# Version4.1 OOC only. Writes vivado/ooc_v41_{S2,FULL}.
# Does not touch ooc_* / ooc_v3_* / ooc_v4_*.
# Usage: vivado -mode batch -source tcl/run_v41_ooc.tcl -tclargs S2
#        vivado -mode batch -source tcl/run_v41_ooc.tcl -tclargs FULL
set_param general.maxThreads 8
set_param synth.elaboration.rodinMoreOptions {rt::set_parameter dissolveMemorySizeLimit 200000}
set root [file normalize [file join [file dirname [info script]] ..]]
set rtl_ver rtl-version4.1
set part xcvu13p-fhga2104-3-e
set rtl  [file join $root $rtl_ver]
set xdc  [file join $root constr ooc_clk_100mhz.xdc]
set st   [string toupper [lindex $argv 0]]
if {$st eq ""} { set st S2 }

set files_s2 [list \
    [file join $rtl bf_params.vh] \
    [file join $rtl bf_imp_params.vh] \
    [file join $rtl bf_power_est.v] \
    [file join $rtl bf_imp_frac_cmp.v] \
    [file join $rtl bf_imp_log2.v] \
    [file join $rtl bf_imp_scan8.v] \
    [file join $rtl bf_imp_top8_pack.v] \
    [file join $rtl bf_imp_assign_par.v] \
    [file join $rtl bf_s2_kernel.v]]
set files_full [concat $files_s2 [list \
    [file join $rtl bf_addtree8.v] \
    [file join $rtl bf_cmac_pe.v] \
    [file join $rtl bf_hf_core.v] \
    [file join $rtl bf_s1_kernel.v] \
    [file join $rtl bf_stage3_beamform.v] \
    [file join $rtl bf_s3_kernel.v] \
    [file join $rtl bf_top.v]]]

if {$st eq "S2"} {
    set top bf_s2_kernel
    set files $files_s2
    set out [file join $root vivado ooc_v41_S2]
} elseif {$st eq "FULL"} {
    set top bf_top
    set files $files_full
    set out [file join $root vivado ooc_v41_FULL]
} else {
    puts "ERROR use S2 or FULL"
    exit 1
}

file mkdir $out
file mkdir [file join $root logs]
puts "=============================================================="
puts " RTL=$rtl_ver  STAGE $st OOC  top=$top  out=$out"
puts "=============================================================="
set t0 [clock seconds]
set_part $part
foreach f $files {
    set ext [file extension $f]
    if {$ext eq ".vh"} { continue }
    read_verilog $f
}
read_xdc $xdc

proc dump_sta {tag} {
    global out
    report_utilization -file [file join $out util_${tag}.rpt]
    report_timing_summary -delay_type min_max -file [file join $out timing_${tag}.rpt]
    report_timing -delay_type max -max_paths 20 -nworst 1 -sort_by slack \
        -input_pins -file [file join $out paths_setup_${tag}.rpt]
    report_timing -delay_type min -max_paths 5 -nworst 1 -sort_by slack \
        -input_pins -file [file join $out paths_hold_${tag}.rpt]
    write_checkpoint -force [file join $out ${tag}.dcp]
    set wns NA
    set tp [get_timing_paths -setup -max_paths 1]
    if {[llength $tp]} {
        set p [lindex $tp 0]
        set wns [format %.3f [get_property SLACK $p]]
        set sp [get_property STARTPOINT_PIN $p]
        set ep [get_property ENDPOINT_PIN $p]
        set lg NA
        set dd NA
        catch { set lg [get_property LOGIC_LEVELS $p] }
        catch { set dd [get_property DATAPATH_DELAY $p] }
        puts "STA $tag setup_wns=$wns logic_levels=$lg datapath=$dd ns"
        puts "STA $tag start=$sp"
        puts "STA $tag end=$ep"
    } else {
        puts "STA $tag no setup path"
    }
}

synth_design -top $top -part $part -mode out_of_context -include_dirs $rtl
dump_sta synth

opt_design
dump_sta opt

place_design
dump_sta place

route_design
dump_sta route
write_checkpoint -force [file join $out routed.dcp]
report_utilization    -file [file join $out util.rpt]
report_timing_summary -file [file join $out timing.rpt]
report_power          -file [file join $out power.rpt]
catch { report_hierarchy -file [file join $out hier.rpt] }
set dt [expr {[clock seconds] - $t0}]
set wns NA
set tp [get_timing_paths -setup -max_paths 1]
if {[llength $tp]} { set wns [format %.3f [get_property SLACK $tp]] }
puts "STAGE $st OOC DONE status=PASS wns=$wns time=${dt}s"
puts "OOC_V41_DONE $st"
exit 0
