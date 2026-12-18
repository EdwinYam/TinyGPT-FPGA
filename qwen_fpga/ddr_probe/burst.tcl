set paths [get_service_paths master]
if {[llength $paths]!=1} {error "ambiguous master"}
set m [lindex $paths 0]
open_service master $m
if {[master_read_32 $m 0 1]!=0x44445233} {error "image mismatch"}
foreach mode {0 1 1 1 1 1} {
 master_write_32 $m 0 [list $mode]
 after 5
 for {set i 0} {$i<100} {incr i} {
   set stats [master_read_32 $m 4 7]
   lassign $stats state wt rt errors sent received ticks
   if {$state==3} break
   after 10
 }
 puts "stats=$stats"
 set bytes [expr {$mode ? 268435456 : 1048576}]
 if {$state!=3 || $errors!=0 || $sent*32!=$bytes || $received!=$sent || $wt==0 || $rt==0} {error "DDR test failed"}
 puts [format "PASS bytes=%d write=%.5f read=%.5f GB/s" $bytes [expr {$bytes*0.125/$wt}] [expr {$bytes*0.125/$rt}]]
}
close_service master $m

