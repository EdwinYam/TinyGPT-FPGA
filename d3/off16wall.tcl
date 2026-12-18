set paths [get_service_paths master]
if {[llength $paths]!=1} {error "check cable"}
set m [lindex $paths 0]
open_service master $m
if {[master_read_32 $m 0 1]!=0x514F3136} {error "wrong image"}
set runs {}
set t0 [clock milliseconds]
for {set i 0} {$i<20} {incr i} {
 foreach id {9707 785 13048 3838 12522} {
  set t [clock milliseconds]
  master_write_32 $m 0 [list $id]
  after 80
  set state 1
  for {set j 0} {$j<80 && $state!=0} {incr j} {
   set pair [master_read_32 $m 4 9]
   set state [lindex $pair 0]
  }
  if {$state!=0} {error timeout}
  set best [lindex $pair 8]
  set now [clock milliseconds]
  lappend runs [format "%d,%d,%d" $id $best [expr {$now-$t}]]
 }
}
set elapsed [expr {[clock milliseconds]-$t0}]
foreach x $runs {puts "WALL $x"}
puts "TOTAL [llength $runs] $elapsed"
close_service master $m




