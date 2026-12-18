source dap.tcl
apselect 1
if {([rd 0x80110088]&1)==0} {error "ARM running"}
apselect 0
foreach p {0 1 15 16 63 64 123456 4194304 8388607} {
 foreach k {0 1 6 7} {
  set a [expr {0x10000000+$p*32+$k*4}]
  set expected [expr {(0xa0000000|($p<<3)|$k)^(0x13579bdf*$k)}]
  set got [rd $a]
  if {$got!=$expected} {error [format "mismatch %08x %08x %08x" $a $got $expected]}
 }
}
puts "PASS 36 FPGA-written words checked via HPS DAP [status]"
finish
