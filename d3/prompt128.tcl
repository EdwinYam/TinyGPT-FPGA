cd [file dirname [info script]]
set paths [get_service_paths master]
if {[llength $paths]!=1} {error "check cable"}
set m [lindex $paths 0]
open_service master $m
if {[master_read_32 $m 0 1]!=0x4b563132} {error signature}
proc run {word delay} {
 global m
 master_write_32 $m 0 [list $word]
 after $delay
 for {set j 0} {$j<4000} {incr j} {
  set r [master_read_32 $m 4 16]
  if {![lindex $r 0]} break
  if {$delay>100} {after 5}
 }
 lassign $r state cycles layers head mat pc layer count best logit hash load token step pos total
 if {$state!=0 || $count!=151936 || $pc!=48 || $layer!=23} {error "invalid state $r"}
 return $r
}
set f [open kv128/prompt.ids r]
set count [gets $f]
set ids [split [string trim [gets $f]]]
close $f
set n [llength $ids]
if {$n<1 || $count<1 || $n+$count>129} {error "invalid context length"}
set i 0
foreach id $ids {
 if {![string is integer -strict $id] || $id<0 || $id>=151643} {error "invalid token"}
 set more [expr {$i==$n-1?$count-1:0}]
 set r [run [expr {$id|($i?0x80000000:0)|($more<<18)}] [expr {75*($more+1)}]]
 incr i
}
set generated {}
set length [expr {[lindex $r 14]-$n+2}]
foreach x [master_read_32 $m [expr {1024+4*($n-1)}] $length] {lappend generated [expr {$x+0}]}
puts "GENERATED $generated"
close_service master $m
