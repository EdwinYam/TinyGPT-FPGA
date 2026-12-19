cd [file dirname [info script]]
set masters [get_service_paths master]
if {[llength $masters]!=1} {error "expected one JTAG master"}
set m [lindex $masters 0]
open_service master $m
if {[master_read_32 $m 0 1]!=0x58505530 || ([master_read_32 $m 4 1]&1)} {error "idle XPU-0 required"}
set f [open build/input.txt r]
set out [open build/output.txt w]
set ran 0
while {[gets $f line]>=0} {
 set cmd [lindex $line 0]
 set a [lindex $line 1]
 set payload [lrange $line 2 end]
 switch -- $cmd {
  W {
   set end [expr {$a+4*[llength $payload]}]
   if {$ran || ($a%4) || !(($a>=4096 && $end<=8192)||($a>=262144 && $end<=524288))} {error "bad upload"}
   for {set i 0} {$i<[llength $payload]} {incr i 128} {
    master_write_32 $m [expr {$a+4*$i}] [lrange $payload $i [expr {$i+127}]]
   }
  }
  GO {
   if {$ran} {error "duplicate launch"}
   master_write_32 $m 0 {1}
   set deadline [expr {[clock milliseconds]+120000}]
   while {([master_read_32 $m 4 1]&1)!=0} {
    if {[clock milliseconds]>$deadline} {error timeout}
    after 1
   }
   set regs [master_read_32 $m 4 9]
   if {[llength $regs]!=9 || ([lindex $regs 0]&0xffff)} {error "device status $regs"}
   foreach v $regs {puts -nonewline $out "[expr {$v&0xffffffff}] "}
   puts $out ""
   set ran 1
  }
  R {
   set n [lindex $payload 0]
   if {!$ran || $a%4 || $a<262144 || $n<1 || $n>128 || $a+4*$n>524288} {error "bad readback"}
   set data [master_read_32 $m $a $n]
   if {[llength $data]!=$n} {error "short response"}
   foreach v $data {
    puts $out "[expr {($a-262144)/4}] [expr {$v&65535}]"
    incr a 4
   }
  }
  default {error "transaction format"}
 }
}
if {!$ran} {error "missing launch"}
close $f
close_service master $m
puts $out COMPLETE
close $out
