# Project-mode GUI, still OOC: VU13P-3, 100 MHz, no pins / no bitstream.
# Creates vivado/gui_v2_full/bf_v2_ooc.xpr  (rtl-version2, top bf_top)
set_param general.maxThreads 8
set root [file normalize [file join [file dirname [info script]] ..]]
source [file join $root tcl rtl_ver.tcl]
set part xcvu13p-fhga2104-3-e
set projdir [file join $root vivado gui_v2_full]
set rtl [file join $root $rtl_ver]

file mkdir $projdir
create_project bf_v2_ooc $projdir -part $part -force

set vfiles [lsort [glob -nocomplain [file join $rtl *.v]]]
add_files -norecurse $vfiles
set_property include_dirs [list $rtl] [current_fileset]
set_property top bf_top [current_fileset]
update_compile_order -fileset sources_1

add_files -fileset constrs_1 -norecurse [file join $root constr ooc_clk_100mhz.xdc]

set simfiles [list \
    [file join $root sim tb_bf_top.v] \
    [file join $root sim tb_s1_kernel.v] \
    [file join $root sim tb_s2_kernel.v] \
    [file join $root sim tb_s3_kernel.v] \
    [file join $root sim tb2_expected_v2.vh]]
add_files -fileset sim_1 -norecurse $simfiles
set_property include_dirs [list $rtl [file join $root sim]] [get_filesets sim_1]
set_property verilog_define NO_VCD [get_filesets sim_1]
set_property top tb_bf_top [get_filesets sim_1]
set_property top_lib xil_defaultlib [get_filesets sim_1]
update_compile_order -fileset sim_1

# Same as batch OOC: no IOB inference
set_property -name {STEPS.SYNTH_DESIGN.ARGS.MORE OPTIONS} -value {-mode out_of_context} -objects [get_runs synth_1]
set_property strategy Flow_PerfOptimized_high [get_runs synth_1]
set_property strategy Performance_Explore [get_runs impl_1]

puts "GUI_PROJECT [file join $projdir bf_v2_ooc.xpr]"
puts "Part $part  top bf_top  synth -mode out_of_context"
puts "Do not Generate Bitstream. No package pins."
