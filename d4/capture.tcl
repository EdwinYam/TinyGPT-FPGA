# D4 v1 capture. One snapshot per command after quiescence.
cd [file dirname [info script]]
set paths [get_service_paths master]
if {[llength $paths]!=1} {error "expected one board"}
set m [lindex $paths 0]
open_service master $m
proc snapshot {} {
 global m
 set words [master_read_32 $m 4096 64]
 if {[llength $words]!=64 || [lindex $words 0]!=0x44340001} {error "D4 ABI mismatch"}
 set row {}
 foreach w $words {lappend row [expr {$w & 0xffffffff}]}
 return [join $row ,]
}
if {[master_read_32 $m 0 1]!=0x4b563132 || [master_read_32 $m 4 1]!=0} {error "decoder not ready"}
snapshot
set counters [open data/counters.csv w]
set labels {signature cycles tokens read_beats write_beats bursts rd_blocked wr_blocked matrix matrix_beats matrix_gap mac_issue attention kv_beats attention_issue kv_fetch load load_beats stream divider embedding attn_block mlp final head head_beats mlp_beats proj_beats restart tail outstanding_gap scales gate up down q k v o kv_gap}
for {set i 0} {$i<24} {incr i} {lappend labels layer$i}
puts $counters "run,position,wall_ms,[join $labels ,]"
set results [open data/results.csv w]
puts $results "run,position,token,cycles,checksum,maxlogit"
proc execute {word index p n} {
 global m counters results
 set start [clock milliseconds]
 master_write_32 $m 0 [list $word]
 after [expr {91*$n}]
 while {1} {
  set r [master_read_32 $m 4 16]
  if {[lindex $r 0]==0} break
  if {[clock milliseconds]-$start>30000} {error timeout}
  after 2
 }
 if {[lindex $r 14]!=$p+$n-1 || [lindex $r 7]!=151936 || [lindex $r 5]!=48} {error "decoder $r"}
 set ids [master_read_32 $m [expr {1024+4*$p}] $n]
 set elapsed [expr {[clock milliseconds]-$start}]
 puts $counters "$index,$p,$elapsed,[snapshot]"
 set cy [master_read_32 $m [expr {1536+4*$p}] $n]
 set hashes [master_read_32 $m [expr {2048+4*$p}] $n]
 set maxima [master_read_32 $m [expr {2560+4*$p}] $n]
 for {set j 0} {$j<$n} {incr j} {
  puts $results [format "%d,%d,%d,%d,%08X,%d" $index [expr {$p+$j}] [lindex $ids $j] [lindex $cy $j] [lindex $hashes $j] [lindex $maxima $j]]
 }
 flush $results
 flush $counters
 return [lindex $ids 0]
}
for {set i 0} {$i<3} {incr i} {
 execute [expr {9707|(127<<18)}] $i 0 128
 puts "RUN $i"
}
set id 9707
for {set p 0} {$p<128} {incr p} {
 set id [execute [expr {$id | ($p ? 0x80000000 : 0)}] 3 $p 1]
}
close $results
close $counters
close_service master $m
puts COMPLETE

