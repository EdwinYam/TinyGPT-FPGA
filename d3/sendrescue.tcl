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
 set f [open D:/Qwen535/mlp/outgptq.bin rb]
 set s [open rescue/model.sum r]
 set total 0
 set elapsed 0
 master_write_32 $m 16 {32505856}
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
  if {(($ptr-32505856)&0x1ffffff)*32!=$total || ($sum&0xffffffff)!=$expected} {error "upload $total $ptr $sum $expected"}
  puts "loaded=$total elapsed_ms=$elapsed"
 }
 close $s
 close $f
 if {$total!=256361984} {error "short image"}
 puts "UPLOAD PASS bytes=$total ms=$elapsed"
}

transfer
close_service master $m



