set hw [lindex [get_hardware_names] 0]
set dev [lindex [get_device_names -hardware_name $hw] 0]
if {![string match "*4BA00477*" $dev]} {error "Wrong target"}
open_device -hardware_name $hw -device_name $dev
device_lock -timeout 3000
proc raw35 {ir op data} {
 device_ir_shift -ir_value $ir -no_captured_ir_value
 set v [device_dr_shift -length 35 -value_in_hex -dr_value [format %09llX [expr {(wide($data)<<3)|$op}]]]
 scan $v %llx n
 return [list [expr {$n&7}] [format 0x%08X [expr {$n>>3}]]]
}
proc scan35 {ir op data} {
 for {set tries 0} {$tries<100} {incr tries} {
  set r [raw35 $ir $op $data]
  if {[lindex $r 0]==2} {return $r}
  if {[lindex $r 0]!=1} {error "DAP ACK $r"}
 }
 error "DAP timeout"
}
proc finish {} {device_unlock; close_device}
proc apselect {ap} {
 scan35 10 4 [expr {$ap<<24}]
 scan35 11 1 0
 set csw [lindex [scan35 10 7 0] 1]
 scan35 11 0 [expr {($csw & 0xffffffc0)|2}]
}
proc rd {a} {
 scan35 11 2 $a
 scan35 11 7 0
 return [lindex [scan35 10 7 0] 1]
}
proc wr {a d} {scan35 11 2 $a; scan35 11 6 $d}
proc status {} {scan35 10 3 0; return [lindex [scan35 10 3 0] 1]}
raw35 8 0 1
after 20
scan35 10 2 0x50000020


