cd [file dirname [info script]]
set paths [get_service_paths master]
if {[llength $paths]!=1} {error "check cable"}
set m [lindex $paths 0]
open_service master $m
if {[master_read_32 $m 0 1]!=0x46383031} {error "wrong image"}
proc infer {word delay} {
 global m
 master_write_32 $m 0 [list $word]
 after $delay
 for {set j 0} {$j<800} {incr j} {
  set r [master_read_32 $m 4 24]
  if {![lindex $r 0]} break
 }
 lassign $r state cycles layers head mat pc layer count best logit hash load token step pos total
 if {$state!=0 || $count!=151936 || $pc!=48 || $layer!=23} {error "invalid state $r"}
 return $r
}
set rows {}
set start [clock milliseconds]
foreach id {9707 785 13048 3838 12522 40 4340 9064 4498 1986 32 1249 6713 10234 5050 5501} {
 set r [infer [expr {$id|(7<<18)}] 655]
 set row [list $id [expr {[lindex $r 14]+1}] [expr {[lindex $r 15]+0}]]
 foreach x [lrange $r 16 [expr {16+[lindex $r 14]}]] {lappend row [expr {$x+0}]}
 lappend rows $row
}
set elapsed [expr {[clock milliseconds]-$start}]
foreach row $rows {puts "VAR $row"}
puts "WALL $elapsed"
close_service master $m
