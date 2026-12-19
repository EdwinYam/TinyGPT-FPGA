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

set dual [expr {[master_read_32 $m 8192 1]==0x44350002}]
if {!$dual} {error "batch 2 required"}
set tag [expr {[master_read_32 $m 4352 1]==0x44360001?"d6":"d5"}]
if {$tag ne $::env(EXPECT_BOARD)} {error "wrong board $tag"}
set ext [open data/$tag-scheduler.csv w]
puts $ext "mode,run,mask,issued,in_mat,conflicts,join_cycles,stores,fences,with_mac"
set labels {signature cycles tokens read_beats write_beats bursts rd_blocked wr_blocked matrix matrix_beats matrix_gap mac_issue attention kv_beats attention_issue kv_fetch load load_beats stream divider embedding attn_block mlp final head head_beats mlp_beats proj_beats restart tail outstanding_gap scales gate up down q k v o kv_gap}
for {set i 0} {$i<24} {incr i} {lappend labels layer$i}

proc execute {index a b} {
 global m counters results dual ext tag mode mask
 if {$dual} {master_write_32 $m 128 [list $b]}
 if {$tag eq "d6"} {master_write_32 $m 132 [list $mask]}
 set start [clock milliseconds]
 master_write_32 $m 0 [list [expr {0x40000000|(127<<18)|$a}]]
 after 12000
 while {1} {
  set r [master_read_32 $m 4 16]
  if {[lindex $r 0]==0} break
  if {[clock milliseconds]-$start>40000} {error timeout}
  after 2
 }
 if {[lindex $r 14]!=127 || [lindex $r 7]!=151936 || [lindex $r 5]!=48} {error "decoder $r"}
 set ids(0) [master_read_32 $m 1024 128]
 if {$dual} {set ids(1) [master_read_32 $m 9216 128]}
 set elapsed [expr {[clock milliseconds]-$start}]
 puts $counters "$index,$a,$b,$elapsed,[snapshot]"
 if {$tag eq "d6"} {
  set extra {}
  foreach x [master_read_32 $m 4356 8] {lappend extra [expr {$x & 0xffffffff}]}
  if {[lindex $extra 0]!=$mask} {error "schedule control mismatch"}
  puts $ext "$mode,$index,[join $extra ,]"
 }
 set cy [master_read_32 $m 1536 128]
 for {set s 0} {$s<=$dual} {incr s} {
  set seed [expr {$s?$b:$a}]
  set hashes [master_read_32 $m [expr {2048+8192*$s}] 128]
  set maxima [master_read_32 $m [expr {2560+8192*$s}] 128]
  for {set j 0} {$j<128} {incr j} {
   puts $results [format "%d,%d,%d,%d,%d,%08X,%d" $index $seed $j [lindex $ids($s) $j] [lindex $cy $j] [lindex $hashes $j] [lindex $maxima $j]]
  }
  puts "RUN $index seed $seed first [lindex $ids($s) 0] last [lindex $ids($s) end] wall $elapsed"
 }
 flush $results
 flush $counters
}
if {$tag eq "d6"} {set configs {serial 0 residual 5 swiglu 2 d6 7}} else {set configs {d5 0}}
foreach {mode mask} $configs {
 set counters [open data/$mode-counts.csv w]
 set results [open data/$mode-out.csv w]
 puts $counters "run,seed_a,seed_b,wall_ms,[join $labels ,]"
 puts $results "run,seed,position,token,cycles,checksum,maxlogit"
 for {set i 0} {$i<3} {incr i} {
  if {$i==1} {execute $i 785 9707} else {execute $i 9707 785}
 }
 close $results
 close $counters
}
close $ext
close_service master $m
puts COMPLETE
