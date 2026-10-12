open_saif {sim/saif_v3/full.saif}
if {[catch {log_saif [get_objects -r /tb_bf_top/dut/*]}]} {
    log_saif /tb_bf_top/dut
}
run -all
close_saif
exit
