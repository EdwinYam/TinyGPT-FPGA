source dap.tcl
apselect 1
if {([rd 0x80110088]&1)==0} {error "ARM must be halted"}
apselect 0
set old [rd 0xffc25080]
if {$old!=0 && $old!=0x1ff} {error "unexpected port mapping"}
wr 0xffc25080 0
if {[rd 0xffc25080]!=0} {error "disable failed"}
puts "reset [status]"
finish
