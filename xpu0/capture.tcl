# All jobs use one SOF. Coalesce consecutive JTAG transfers, at most 128 words.
cd [file dirname [info script]]
set paths [get_service_paths master]
if {[llength $paths]!=1} {error "one master required"}
set m [lindex $paths 0]
open_service master $m
if {[master_read_32 $m 0 1]!=0x58505530} {error "wrong image"}
set prefix data
set jobs {serial overlap train edge transpose fault1 fault2 fault3 fault4 fault5 fault6}
if {[info exists ::env(XPU0_SINGLE)] && $::env(XPU0_SINGLE) eq "1"} {
 set jobs {custom}
 set prefix build
}
set metrics [open $prefix/board.csv w]
puts $metrics "name,pc,error,cycles,issued,macs,vector,busy_overlap,stalls,events,parallel_issue,words"
set captures [open $prefix/outputs.csv w]
puts $captures "name,address,value"
proc flush_block {kind addr vals} {
 global m name captures count
 if {![llength $vals]} return
 if {$kind==0} {
  master_write_32 $m $addr $vals
 } elseif {$kind==2} {
  set got [master_read_32 $m $addr [llength $vals]]
  if {[llength $got]!=[llength $vals]} {error "short read"}
  foreach x $got y $vals {
   if {$x!=$y} {error "$name address $addr expected $y got $x"}
   if {$addr>=262144} {
    puts $captures "$name,[expr {($addr-262144)/4}],[expr {($x^32768)-32768}]"
    incr count
   }
   incr addr 4
  }
 } else {error "bad record kind"}
}
set total 0
foreach name $jobs {
 set path images/$name.bus
 if {$name eq "custom"} {set path build/custom.bus}
 set f [open $path r]
 set kind -1
 set start 0
 set vals {}
 set count 0
 set status {}
 while {[gets $f line]>=0} {
  lassign $line k a value
  if {$k!=$kind || $a!=$start+4*[llength $vals] || [llength $vals]>=128} {
   flush_block $kind $start $vals
   set vals {}
   set kind $k
   set start $a
  }
  if {$k==1} {
   master_write_32 $m 0 {1}
   set deadline [expr {[clock milliseconds]+5000}]
   while {([master_read_32 $m 4 1]&1)!=0} {
    if {[clock milliseconds]>$deadline} {error "timeout $name"}
   }
   foreach x [master_read_32 $m 4 9] {lappend status [expr {$x&0xffffffff}]}
  } else {lappend vals $value}
 }
 close $f
 flush_block $kind $start $vals
 set s [lindex $status 0]
 if {[llength $status]!=9} {error "missing status"}
 puts $metrics "$name,[expr {$s>>16}],[expr {($s>>8)&255}],[join [lrange $status 1 end] ,],$count"
 puts "PASS $name words=$count status=$status"
 flush $metrics
 flush $captures
 incr total $count
}
close $metrics
close $captures
close_service master $m
puts "COMPLETE $total"

