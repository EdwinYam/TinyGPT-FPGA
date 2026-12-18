cd [file dirname [info script]]
set paths [get_service_paths master]
if {[llength $paths]!=1} {error "check JTAG"}
set m [lindex $paths 0]
open_service master $m
if {[master_read_32 $m 0 1]!=0x4d414331} {error "wrong image"}
proc runjob {offset n width} {
 global m
 set count [expr {$n*$width/64}]
 if {$count%16 || $offset%32} {error alignment}
 master_write_32 $m 4 [list [expr {$offset/32}] $count [expr {$width/128-1}]]
 master_write_32 $m 0 {1}
 for {set t 0} {$t<200} {incr t} {
  set stats [master_read_32 $m 4 9]
  lassign $stats busy cycles rows got ptr checksum groups issued sub
  if {!$busy} break
  after 2
 }
 if {$busy || $rows!=$n || $got!=$count || $issued!=$count || $groups*2!=$count || !$cycles} {error "bad job $stats"}
 puts [format "rows=%d width=%d cycles=%d GB/s=%.6f" $rows $width $cycles [expr {3.2*$got/$cycles}]]
 return [expr {$cycles+0}]
}
proc transfer {} {
 global m
 set f [open ../qwen_fpga/qwen.bin rb]
 set s [open ../qwen_fpga/sums.txt r]
 set total 0
 set elapsed 0
 master_write_32 $m 16 {0}
 while {[gets $s hex]>=0} {
  set data [read $f 4194304]
  set out [open part.bin wb]
  puts -nonewline $out $data
  close $out
  set start [clock milliseconds]
  master_write_from_file $m part.bin 0x20000000
  incr elapsed [expr {[clock milliseconds]-$start}]
  incr total [string length $data]
  lassign [master_read_32 $m 20 2] ptr sum
  set expected 0x[string trim $hex]
  if {$ptr*32!=$total || ($sum&0xffffffff)!=$expected} {error "upload $total $ptr $sum $expected"}
  puts "loaded=$total elapsed_ms=$elapsed"
 }
 close $s
 close $f
 if {$total!=248947968} {error "short image"}
 puts "UPLOAD PASS bytes=$total ms=$elapsed"
}
proc testall {} {
 global m
 master_write_from_file $m ../qwen_fpga/act.bin 131072
 runjob 72884224 896 896
 master_read_to_file $m qtest.bin 65536 3584
 for {set i 0} {$i<5} {incr i} {
  set a [runjob 0 434560 896]
  set b [runjob 194682880 21504 4864]
  puts [format "SCAN cycles=%d ms=%.5f" [expr {$a+$b}] [expr {($a+$b)/100000.0}]]
 }
 set out [open hw.bin wb]
 foreach {start rows width} {0 434560 896 194682880 21504 4864} {
  for {set r 0} {$r<$rows} {incr r $n} {
   set n [expr {min(16384,$rows-$r)}]
   runjob [expr {$start+$r*$width/2}] $n $width
   master_read_to_file $m rows.bin 65536 [expr {4*$n}]
   set f [open rows.bin rb]
   puts -nonewline $out [read $f]
   close $f
  }
 }
 close $out
 puts "READBACK COMPLETE"
}
