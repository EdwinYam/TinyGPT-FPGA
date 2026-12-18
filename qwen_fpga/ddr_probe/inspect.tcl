source dap.tcl
apselect 1
if {([rd 0x80110088]&1)==0} {error "ARM must be halted"}
apselect 0
set static [rd 0xffc2505c]
if {$static!=2} {error "unexpected staticcfg $static"}
foreach off {0x64 0x68 0x6c 0x70 0x74 0x78 0x80} {
 puts "$off [rd [expr {0xffc25000+$off}]]"
}
puts [status]
finish
