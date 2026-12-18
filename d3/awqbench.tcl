# Each run starts at position zero with no history.
set paths [get_service_paths master]
if {[llength $paths]!=1} {error "check cable"}
set m [lindex $paths 0]
open_service master $m
if {[master_read_32 $m 0 1]!=0x51325751} {error "wrong image"}
foreach id {9707 785 13048 3838 12522 40 4340 9064 4498 1986 32 1249 6713 10234 5050 5501 15191 1654 3872 641 15216 5404 2132 2610} {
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
 set f [open ahw_$id.txt w]
 foreach h $hs {puts $f [format %08X [expr {$h&0xffffffff}]]}
 puts $f [format "%d %d %08X" $best $logit $hash]
 close $f
 master_read_to_file $m ahw_$id.bin 131072 10752
}
close_service master $m
puts "COMPLETE"

