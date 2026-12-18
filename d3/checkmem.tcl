source ../qwen_fpga/ddr_probe/dap.tcl
apselect 1
if {([rd 0x80110088]&1)==0} {error "ARM running"}
apselect 0
set f [open ../qwen_fpga/qwen.bin rb]
set n 0
foreach p {0 32 4194300 4194304 72884224 194682880 246980604 246980608 247123712 248947936 248947964} {
 seek $f $p
 binary scan [read $f 4] i x
 set got [rd [expr {0x10000000+$p}]]
 if {$got!=($x&0xffffffff)} {error "mismatch $p $got $x"}
 incr n
}
close $f
puts "PASS DDR samples=$n [status]"
finish
