source dap.tcl
apselect 0
if {[rd 0xffff0000]!=0xea00001a} {error "check SPL"}
apselect 1
if {([rd 0x80110088]&1)==0} {error "not halted"}
wr 0x80110088 0x6000
puts "sync [rd 0x80110088]"
wr 0x80110080 0xffff0000
puts "sync [rd 0x80110088]"
wr 0x80110084 0xee100e15
puts "sync [rd 0x80110088]"
wr 0x80110084 0xe12fff10
puts "sync [rd 0x80110088]"
wr 0x80110088 0x4000
puts "sync [rd 0x80110088]"
wr 0x80110090 2
puts "sync [rd 0x80110088]"
after 1500
set ds [rd 0x80110088]
puts "DSCR $ds"
if {$ds&1} {
 wr 0x80110088 0x6000
puts "sync [rd 0x80110088]"
 wr 0x80110084 0xe1a0000f
puts "sync [rd 0x80110088]"
 wr 0x80110084 0xee000e15
puts "sync [rd 0x80110088]"
 puts "PC+8 [rd 0x8011008c]"
}
apselect 0
puts [status]
finish
