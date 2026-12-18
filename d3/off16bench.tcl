# Each run starts at position zero with no history.
set paths [get_service_paths master]
if {[llength $paths]!=1} {error "check cable"}
set m [lindex $paths 0]
open_service master $m
if {[master_read_32 $m 0 1]!=0x514F3136} {error "wrong image"}
foreach id {9707 785 13048 3838 12522 40 4340 9064 4498 1986 32 1249 6713 10234 5050 5501 15191 1654 3872 641 15216 5404 2132 2610 131424 1372 38757 67542 31829 10617 47656 107742 111368 19392 136465 25077 98869 62834 117070 40400 79996 128135 76999 76342 97940 43351 36855 18281 54310 101965 91100 43531 5348 32355 135187 128559 18762 54031 22525 37373 56712 140807 254 92639 91904 116645 57084 27721 67095 82610 30979 22329 123732 2257 17351 9272 48830 121517 46775 44840 71118 73420 109160 45437 120896 91419 132298 91829} {
 master_write_32 $m 0 [list $id]
 after 90
 for {set j 0} {$j<200} {incr j} {
  set r [master_read_32 $m 4 14]
  lassign $r state cycles layers head mat pc layer count best logit hash load token step
  if {!$state} break
  after 3
 }
 if {$state!=0 || $count!=151936 || $pc!=48 || $layer!=23 || $token!=$id} {error "invalid state $r"}
 puts [format "GEN %d %d %d %d %d %d %d %d %08X %d" $id $best $cycles $layers $head $mat $load $logit $hash $step]
 set hs [master_read_32 $m 256 24]
 set f [open official/hw_$id.txt w]
 foreach h $hs {puts $f [format %08X [expr {$h&0xffffffff}]]}
 puts $f [format "%d %d %08X" $best $logit $hash]
 close $f
 master_read_to_file $m official/hw_$id.bin 131072 10752
}
close_service master $m
puts "COMPLETE"


