source dap.tcl
apselect 1
if {([rd 0x80110088]&1)==0} {error "ARM must remain halted"}
apselect 0
if {[rd 0xffc2505c]!=2} {error "unexpected DDR controller state"}
if {[rd 0xffc25080]!=0} {error "ports already enabled"}
wr 0xffc2505c 10
after 10
foreach {off mask expect} {0x64 0x3 3 0x68 0x7 0 0x6c 0x7 0 0x70 0xffff 0 0x74 0xffff 0 0x78 3 3} {
 set val [rd [expr {0xffc25000+$off}]]
 puts "$off $val"
 if {($val & $mask)!=$expect} {error "port mapping mismatch"}
}
wr 0xffc25080 0x1ff
puts "enabled [rd 0xffc25080] [status]"
finish
