# Post-impl SAIF: walk instance scopes (get_scopes -r), not get_objects -r.
# xsim 2018.3 has no log_saif -r.
open_saif {sim/saif_v3/full_impl.saif}
puts "SAIF_LOG_START"
set_msg_config -id {Simtcl 6-168} -limit 8
set_msg_config -id {Simtcl 6-169} -limit 8

set scopes [get_scopes -r /tb_bf_top/dut]
puts "SAIF_SCOPES [llength $scopes]"
set nlog 0
set nsc 0
foreach s $scopes {
    incr nsc
    if {[string match *Always* $s]} { continue }
    if {[string match *Initial* $s]} { continue }
    if {[string match *NetRegassign* $s]} { continue }
    if {[string match */glbl* $s]} { continue }
    set objs {}
    if {[catch {set objs [get_objects ${s}/*]}]} { continue }
    set n [llength $objs]
    if {$n == 0} { continue }
    if {$n <= 400} {
        if {![catch {log_saif $objs}]} { incr nlog $n }
    } else {
        set i 0
        set chunk {}
        foreach o $objs {
            lappend chunk $o
            incr i
            if {$i >= 400} {
                if {![catch {log_saif $chunk}]} { incr nlog $i }
                set chunk {}
                set i 0
            }
        }
        if {[llength $chunk] > 0 && ![catch {log_saif $chunk}]} { incr nlog [llength $chunk] }
    }
    if {($nsc % 100) == 0} {
        puts "SAIF_LOG_PROG nsc=$nsc logged~$nlog"
    }
}
puts "SAIF_LOG_READY nsc=$nsc logged~$nlog"
run -all
close_saif
puts "SAIF_XSIM_DONE"
exit
