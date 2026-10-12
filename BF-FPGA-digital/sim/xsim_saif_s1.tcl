open_saif {sim/saif/s1.saif}
if {[catch {log_saif [get_objects -r /tb_s1_kernel/dut/*]}]} {
    log_saif /tb_s1_kernel/dut
}
run -all
close_saif
exit
