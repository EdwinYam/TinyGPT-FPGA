source dap.tcl
set f [open {tools/upds/$R0/Monitor_Program/arm_tools/u-boot-spl.de1-soc.srec}]
set data {}
while {[gets $f line]>=0} {
 if {[string range $line 0 1] ne "S3"} continue
 set sum 0
 foreach byte [regexp -all -inline {..} [string range $line 2 end]] {incr sum [scan $byte %x]}
 if {($sum&255)!=255} {error checksum}
 scan [string range $line 4 11] %llx a
 if {$a<0xffff0000 || $a>0xffff6920} {error range}
 while {$a>0xffff0000+4*[llength $data]} {lappend data 0}
 if {$a!=0xffff0000+4*[llength $data]} {error address}
 foreach w [regexp -all -inline {........} [string range $line 12 end-2]] {
   binary scan [binary format H* $w] i v
   lappend data [expr {$v&0xffffffff}]
 }
}
close $f
if {[llength $data]!=6732} {error "size [llength $data]"}
apselect 1
wr 0x80110088 0x4000
wr 0x80110090 1
after 10
if {([rd 0x80110088]&1)==0} {error "not halted"}
apselect 0
set a 0xffff0000
foreach v $data {wr $a $v; incr a 4}
puts "loaded [status]"
set a 0xffff0000
foreach v $data {
 set got [rd $a]
 if {$got!=$v} {error "verify $a $got $v"}
 incr a 4
}
puts "verified [status]"
finish

