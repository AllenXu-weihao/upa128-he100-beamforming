open_saif {sim/saif/s3.saif}
if {[catch {log_saif [get_objects -r /tb_s3_kernel/dut/*]}]} {
    log_saif /tb_s3_kernel/dut
}
run -all
close_saif
exit
