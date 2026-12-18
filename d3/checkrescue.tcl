source ../qwen_fpga/ddr_probe/dap.tcl
apselect 1
if {([rd 0x80110088]&1)==0} {error "ARM running"}
apselect 0
set f [open D:/Qwen535/mlp/outgptq.bin rb]
set n 0
foreach p {0 4 51200 59392 65536 1507328 1572864 1576448 4194304 2585600 4832768 7079936 38904256 1638400 1638432 16777216 180035584 256361980} {
 seek $f $p
 binary scan [read $f 4] i x
 set got [rd [expr {0x0e000000+$p}]]
 if {$got!=($x&0xffffffff)} {error "mismatch $p $got $x"}
 incr n
}
close $f
puts "PASS DDR samples=$n [status]"
finish




