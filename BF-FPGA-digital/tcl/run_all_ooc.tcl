# Three-stage OOC on VU13P-3 @ 100 MHz. Vivado 2018.3 non-project.
# Writes reports + CSV + Markdown experiment log.
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
source [file join $root tcl rtl_ver.tcl]
set part xcvu13p-fhga2104-3-e
set clk_ns 10.000
set freq_mhz 100.0
set rtl  [file join $root $rtl_ver]
set xdc  [file join $root constr ooc_clk_100mhz.xdc]
set logd [file join $root logs]
set rptroot [file join $root vivado]
file mkdir $logd
file mkdir $rptroot

set stamp [clock format [clock seconds] -format "%Y%m%d_%H%M%S"]
set csv   [file join $logd "exp_${stamp}.csv"]
set md    [file join $logd "exp_${stamp}.md"]
set sumcsv [file join $logd experiment_log.csv]

proc grep1 {pat txt def} {
    if {[regexp $pat $txt -> v]} { return $v }
    return $def
}

proc run_stage {name top files cycles_est root rtl xdc part rptroot} {
    puts "=============================================================="
    puts " STAGE $name OOC START  top=$top"
    puts "=============================================================="
    set out [file join $rptroot "ooc_$name"]
    file mkdir $out
    set t0 [clock seconds]
    set status FAIL
    set wns NA
    set tns NA
    set lut NA
    set ff NA
    set dsp NA
    set bram NA
    set pw NA
    catch {close_design}
    if {[catch {
        set_part $part
        foreach f $files { read_verilog $f }
        read_xdc $xdc
        synth_design -top $top -part $part -mode out_of_context -include_dirs $rtl
        opt_design
        place_design
        route_design
        write_checkpoint -force [file join $out routed.dcp]
        report_utilization    -file [file join $out util.rpt]
        report_timing_summary -file [file join $out timing.rpt]
        report_power          -file [file join $out power.rpt]
        set tp [get_timing_paths -setup -max_paths 1]
        if {[llength $tp]} {
            set wns [format %.3f [get_property SLACK $tp]]
        }
        set utxt [read [open [file join $out util.rpt] r]]
        set lut  [grep1 {CLB LUTs[[:space:]]*\|[[:space:]]*([0-9,]+)} $utxt NA]
        set ff   [grep1 {CLB Registers[[:space:]]*\|[[:space:]]*([0-9,]+)} $utxt NA]
        if {$ff eq "NA"} { set ff [grep1 {Register as Flip Flop[[:space:]]*\|[[:space:]]*([0-9,]+)} $utxt NA] }
        set dsp  [grep1 {DSP48E2[[:space:]]*\|[[:space:]]*([0-9,]+)} $utxt NA]
        if {$dsp eq "NA"} { set dsp [grep1 {DSPs[[:space:]]*\|[[:space:]]*([0-9,]+)} $utxt NA] }
        set bram [grep1 {Block RAM Tile[[:space:]]*\|[[:space:]]*([0-9.,]+)} $utxt NA]
        set ptxt [read [open [file join $out power.rpt] r]]
        set pw   [grep1 {Total On-Chip Power \\(W\\)[[:space:]]*\\|[[:space:]]*([0-9.]+)} $ptxt NA]
        if {$pw eq "NA"} { set pw [grep1 {Total On-Chip Power[^\|]*\|[[:space:]]*([0-9.]+)} $ptxt NA] }
        set tntxt [read [open [file join $out timing.rpt] r]]
        set status PASS
        catch {close_design}
    } err]} {
        puts "STAGE $name ERROR: $err"
        set status "FAIL: $err"
        catch {close_design}
    }
    set dt [expr {[clock seconds] - $t0}]
    dict set ::R $name [dict create status $status wns $wns tns $tns lut $lut ff $ff dsp $dsp bram $bram power $pw cycles $cycles_est sec $dt]
    puts "STAGE $name OOC DONE status=$status wns=$wns power=$pw time=${dt}s"
    return $status
}

# Fix grep1 scope inside run_stage — define globally already.

set files_s3 [list \
    [file join $rtl bf_stage3_beamform.v] \
    [file join $rtl bf_s3_kernel.v]]
set files_s2 [list \
    [file join $rtl bf_power_est.v] \
    [file join $rtl bf_slnr_div.v] \
    [file join $rtl bf_s6_select.v] \
    [file join $rtl bf_s2_kernel.v]]
set files_s1 [list \
    [file join $rtl bf_addtree8.v] \
    [file join $rtl bf_cmac_pe.v] \
    [file join $rtl bf_hf_core.v] \
    [file join $rtl bf_s1_kernel.v]]

# Copy hf_core / stage3 into rtl if missing
foreach f {bf_hf_core.v bf_stage3_beamform.v} {
    if {![file exists [file join $rtl $f]]} {
        puts "ERROR missing $rtl/$f"
        exit 1
    }
}

set ::R [dict create]
# Smallest first so a machine/tool problem shows up quickly.
run_stage S3 bf_s3_kernel $files_s3 8     $root $rtl $xdc $part $rptroot
run_stage S2 bf_s2_kernel $files_s2 7800  $root $rtl $xdc $part $rptroot
run_stage S1 bf_s1_kernel $files_s1 2432  $root $rtl $xdc $part $rptroot

proc energy {pw cyc} {
    if {![string is double -strict $pw]} { return NA }
    return [format %.4f [expr {$pw * double($cyc) / 100.0}]]
}

set hdr "timestamp,stage,part,clk_ns,mode,status,wns_ns,tns_ns,lut,ff,dsp,bram,power_w,cycles_est,energy_uJ,runtime_s"
if {![file exists $sumcsv]} {
    set f [open $sumcsv w]
    puts $f $hdr
    close $f
}
set fcsv [open $csv w]
puts $fcsv $hdr
set fmd [open $md w]
puts $fmd "# OOC experiment $stamp"
puts $fmd ""
puts $fmd "- Part: `$part`"
puts $fmd "- Clock: ${clk_ns} ns (100 MHz)"
puts $fmd "- Mode: out_of_context (no IOB / no board pins)"
puts $fmd "- Vivado: 2018.3"
puts $fmd "- RTL: `$rtl_ver` (version2 OOC; do not mix with bf_ooc_100mhz v1 reports)"
puts $fmd ""
puts $fmd "| Stage | Status | WNS (ns) | LUT | FF | DSP | BRAM | Power (W) | Cycles | Energy (uJ) | Runtime (s) |"
puts $fmd "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"

foreach st {S1 S2 S3} {
    if {![dict exists $::R $st]} { continue }
    set d [dict get $::R $st]
    set en [energy [dict get $d power] [dict get $d cycles]]
    set line [join [list $stamp $st $part $clk_ns OOC \
        [string map {, ;} [dict get $d status]] \
        [dict get $d wns] [dict get $d tns] \
        [dict get $d lut] [dict get $d ff] [dict get $d dsp] [dict get $d bram] \
        [dict get $d power] [dict get $d cycles] $en [dict get $d sec]] ","]
    puts $fcsv $line
    set fa [open $sumcsv a]
    puts $fa $line
    close $fa
    puts $fmd "| $st | [dict get $d status] | [dict get $d wns] | [dict get $d lut] | [dict get $d ff] | [dict get $d dsp] | [dict get $d bram] | [dict get $d power] | [dict get $d cycles] | $en | [dict get $d sec] |"
}
puts $fmd ""
puts $fmd "Energy: E_uJ = P_W * N_cycles / 100  (100 MHz). Vectorless power; SAIF later."
puts $fmd "Reports: `vivado/ooc_S1|S2|S3/`"
close $fcsv
close $fmd
puts "EXP LOG $md"
puts "OOC ALL DONE"
exit 0
