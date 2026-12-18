source dap.tcl
apselect 1
if {([rd 0x80110088]&1)==0} {error "ARM running"}
apselect 0
set addresses {0x10000000 0x20000000 0x30000000 0x3ffff000}
foreach a $addresses {set orig($a) [rd $a]}
set bad 0
foreach p {0x5aa53cc3 0xa55ac33c} {
 foreach a $addresses {wr $a [expr {$a^$p}]}
 foreach a $addresses {
  set got [rd $a]
  if {$got!=($a^$p)} {incr bad}
  puts "$a $got"
 }
}
foreach a $addresses {wr $a $orig($a)}
foreach a $addresses {if {[rd $a]!=$orig($a)} {incr bad}}
set st [status]
finish
if {$bad || $st!=0xf0000000} {error "bad=$bad DAP=$st"}
puts "PASS DDR3 JTAG 4 addresses 2 patterns restored"
