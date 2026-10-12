open_saif {sim/saif_v3/s2.saif}
if {[catch {log_saif [get_objects -r /tb_s2_kernel/dut/*]}]} {
    log_saif /tb_s2_kernel/dut
}
run -all
close_saif
exit
