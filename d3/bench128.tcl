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
set f [open kv128/ref.csv r]
gets $f
while {[gets $f line]>=0} {
 lassign [split [string trim $line] ,] tag id p target
 set r [run [expr {$id | ($p>0 ? 0x80000000 : 0)}] 88]
 lassign $r state cycles layers head mat pc layer count best logit hash load token step pos total
 if {$pos!=$p || $token!=$id} {error "bad position $tag $r"}
 set hs [master_read_32 $m 256 24]
 set out [open kv128/h_$tag.txt w]
 foreach h $hs {puts $out [format %08X [expr {$h&0xffffffff}]]}
 puts $out [format "%d %d %08X" $best $logit $hash]
 close $out
 master_read_to_file $m kv128/h_$tag.bin 131072 10752
 puts [format "STEP %d %d %d %d %d %d %d %08X" $pos $token $best $cycles $layers $mat $load $hash]
}
close $f
for {set i 0} {$i<3} {incr i} {
 set start [clock milliseconds]
 set r [run [expr {9707|(127<<18)}] 11700]
 set ids [master_read_32 $m 1024 128]
 set elapsed [expr {[clock milliseconds]-$start}]
 set n [expr {[lindex $r 14]+1}]
 set cy [master_read_32 $m 1536 128]
 set hash [master_read_32 $m 2048 128]
 set maxs [master_read_32 $m 2560 128]
 puts [format "RUN %d %d %d %d" $i $n [lindex $r 15] $elapsed]
 set o [open kv128/run$i.csv w]
 puts $o "position,token,cycles,checksum,maxlogit"
 for {set j 0} {$j<$n} {incr j} {
  puts $o [format "%d,%d,%d,%08X,%d" $j [lindex $ids $j] [lindex $cy $j] [lindex $hash $j] [lindex $maxs $j]]
 }
 close $o
}
close_service master $m
puts COMPLETE
