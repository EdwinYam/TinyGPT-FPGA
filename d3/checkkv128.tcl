source ../qwen_fpga/ddr_probe/dap.tcl
apselect 1
if {([rd 0x80110088]&1)==0} {error "ARM running"}
apselect 0
set f [open kv128/kv.bin rb]
set n 0
foreach l {0 1 12 21 23} {
 foreach p {0 7 8 63 64 126 127} {
  foreach b {0 15 16 31} {
   set offset [expr {(($l*128+$p)*32+$b)*32}]
   seek $f $offset
   binary scan [read $f 8] ii k v
   set expect [expr {(($v&0x3ffff)|($k<<18))&0xffffffff}]
   set actual [rd [expr {0x0d000000+$offset}]]
   if {$actual!=$expect} {error "KV mismatch $l $p $b $actual $expect"}
   incr n
  }
 }
}
close $f
puts "PASS KV samples=$n"
finish
