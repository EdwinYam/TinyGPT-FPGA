set masters [get_service_paths master]
if {[llength $masters]!=1} {error "expected one master"}
set m [lindex $masters 0]
open_service master $m
if {[master_read_32 $m 8192 1]!=0x58505533} {error "v03 required"}
set ch [socket 127.0.0.1 $::env(XPU_PORT)]
fconfigure $ch -translation lf -buffering line
puts $ch "READY $::env(XPU_COOKIE)"
proc request {m ch} {
 set data {}
 while {[gets $ch line]>=0} {
  set op [lindex $line 0]
  set a [lindex $line 1]
  switch -- $op {
   W - R {
    set words [lrange $line 2 end]
    if {$op=="W"} {set n [llength $words]} else {set n [lindex $words 0]}
    set end [expr {$a+4*$n}]
    if {$a%4 || $n<1 || !(($a>=4096 && $end<=8960)||($a>=32768 && $end<=49152)||($a>=262144 && $end<=524288))} {error "range"}
    for {set i 0} {$i<$n} {incr i 128} {
     set p [expr {$a+4*$i}]
     if {$op=="W"} {
      master_write_32 $m $p [lrange $words $i [expr {$i+127}]]
     } else {
      set len [expr {min(128,$n-$i)}]
      set chunk [master_read_32 $m $p $len]
      if {[llength $chunk]!=$len} {error "short read"}
      set data [concat $data $chunk]
     }
    }
   }
   WAIT {
    set deadline [expr {[clock milliseconds]+10000}]
    set polls 0
    while {1} {
     set regs [master_read_32 $m 8200 3]
     incr polls
     if {[lindex $regs 2]!=0} {error "ring fault"}
     if {[lindex $regs 0]==$a} break
     if {[clock milliseconds]>$deadline} {error "queue timeout"}
    }
    lappend data $polls
   }
   END {puts $ch "OK [join $data]";return 1}
   QUIT {return 0}
   default {error "unknown command"}
  }
 }
 return 0
}
if {[catch {while {[request $m $ch]} {}} why]} {catch {puts $ch "ERROR $why"}}
close_service master $m
close $ch
