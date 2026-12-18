cd [file dirname [info script]]
set paths [get_service_paths master]
if {[llength $paths]!=1} {error "check cable"}
set m [lindex $paths 0]
open_service master $m
set signature [master_read_32 $m 0 1]
if {$signature!=0x53383031 && $signature!=0x46383031} {error "wrong image"}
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
set f [open self16/prompt.ids r]
set ids [split [string trim [read $f]]]
close $f
set n [llength $ids]
if {$n<1 || $n>8} {error "prompt must be 1 to 8 tokens"}
set i 0
foreach id $ids {
 if {![string is integer -strict $id] || $id<0 || $id>=151643} {error "invalid id"}
 set more [expr {$i==$n-1?8-$n:0}]
 set r [infer [expr {$id|($i?0x80000000:0)|($more<<18)}] 75]
 incr i
}
set generated {}
for {set i [expr {$n-1}]} {$i<=[lindex $r 14]} {incr i} {
 lappend generated [expr {[lindex $r [expr {16+$i}]]+0}]
}
puts "GENERATED $generated"
close_service master $m

