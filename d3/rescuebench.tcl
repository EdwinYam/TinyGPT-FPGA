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
set ref [open rescue/ref.csv r]
gets $ref
while {[gets $ref line]>=0} {
 lassign [split [string trim $line] ,] tag id p target
 set r [infer [expr {$id | ($p>0 ? 0x80000000 : 0)}] 82]
 lassign $r state cycles layers head mat pc layer count best logit hash load token step pos total
 if {$pos!=$p || $token!=$id} {error "bad position $tag $r"}
 puts [format "SEQ %s %d %d %d %d %d %d %d %d %08X %d" $tag $id $pos $best $cycles $layers $head $mat $logit $hash $step]
 set hs [master_read_32 $m 256 24]
 set f [open rescue/h_$tag.txt w]
 foreach h $hs {puts $f [format %08X [expr {$h&0xffffffff}]]}
 puts $f [format "%d %d %08X" $best $logit $hash]
 close $f
 master_read_to_file $m rescue/h_$tag.bin 131072 10752
}
close $ref
set start [clock milliseconds]
set records {}
for {set j 0} {$j<10} {incr j} {
 set r [infer [expr {9707 | (7<<18)}] 690]
 set row [list [expr {[lindex $r 15]+0}]]
 foreach x [lrange $r 16 23] {lappend row [expr {$x+0}]}
 lappend records $row
}
set elapsed [expr {[clock milliseconds]-$start}]
foreach row $records {puts "AUTO $row"}
puts "WALL $elapsed"
close_service master $m
puts COMPLETE

