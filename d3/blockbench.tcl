set paths [get_service_paths master]
if {[llength $paths]!=1} {error "check cable"}
set m [lindex $paths 0]
open_service master $m
if {[master_read_32 $m 0 1]!=0x424c4b30} {error "wrong FPGA image"}
for {set round 0} {$round<5} {incr round} {
 foreach pos {0 1} {
  master_write_32 $m 0 [list $pos]
  after 2
  for {set i 0} {$i<100} {incr i} {
   lassign [master_read_32 $m 4 9] state cycles front gemv att pc tag gain step
   if {$state==0} break
   after 2
  }
  if {$state!=0 || $pc!=63 || $tag!=$pos || $cycles==0} {error "state=$state pc=$pc tag=$tag cycles=$cycles"}
  puts [format "RUN %d %d %d %d %d %d" $round $pos $cycles $front $gemv $att]
  master_read_to_file $m real${pos}_${round}.bin 131072 80896
 }
}
close_service master $m
puts "COMPLETE"
