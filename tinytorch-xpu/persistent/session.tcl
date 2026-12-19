# One exclusive connection for a Python Session. Localhost only, no eval.
set masters [get_service_paths master]
if {[llength $masters]!=1} {error "expected one JTAG master"}
set m [lindex $masters 0]
open_service master $m
if {[master_read_32 $m 0 1]!=0x58505530 || ([master_read_32 $m 4 1]&1)} {error "idle XPU-0 required"}
set ch [socket 127.0.0.1 $::env(XPU_PORT)]
fconfigure $ch -translation lf -buffering line
puts $ch "READY $::env(XPU_COOKIE)"
proc request {m ch} {
 set regs {}
 set data {}
 set polls 0
 while {[gets $ch line]>=0} {
  set op [lindex $line 0]
  set a [lindex $line 1]
  switch -- $op {
   W {
    set words [lrange $line 2 end]
    set end [expr {$a+4*[llength $words]}]
    if {[llength $regs] || $a%4 || !(($a>=4096 && $end<=8192)||($a>=262144 && $end<=524288))} {error "bad upload"}
    for {set i 0} {$i<[llength $words]} {incr i 128} {
     master_write_32 $m [expr {$a+4*$i}] [lrange $words $i [expr {$i+127}]]
    }
   }
   GO {
    if {[llength $regs]} {error "duplicate launch"}
    master_write_32 $m 0 {1}
    # One final completion observation. No barriers between graph stages.
    set deadline [expr {[clock milliseconds]+60000}]
    while {1} {
     set regs [master_read_32 $m 4 9]
     incr polls
     if {[llength $regs]!=9} {error "short status"}
     if {([lindex $regs 0]&1)==0} break
     if {[clock milliseconds]>$deadline} {error "timeout"}
    }
    if {[lindex $regs 0]&65535} {error "device fault $regs"}
   }
   R {
    set n [lindex $line 2]
    if {![llength $regs] || $a%4 || $a<262144 || $n<1 || $a+4*$n>524288} {error "bad fetch"}
    for {set i 0} {$i<$n} {incr i 128} {
     set chunk [expr {min(128,$n-$i)}]
     set block [master_read_32 $m [expr {$a+4*$i}] $chunk]
     if {[llength $block]!=$chunk} {error "short response"}
     foreach v $block {lappend data [expr {($v^32768)-32768}]}
    }
   }
   END {
    if {![llength $regs]} {error "missing launch"}
    puts $ch "OK $polls [join $regs] [join $data]"
    return 1
   }
   QUIT {return 0}
   default {error "unknown command"}
  }
 }
 return 0
}
if {[catch {while {[request $m $ch]} {}} why]} {catch {puts $ch "ERROR $why"}}
close_service master $m
close $ch
