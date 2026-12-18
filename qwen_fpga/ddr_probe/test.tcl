source dap.tcl
puts [scan35 10 2 0x50000000]
after 20
puts [scan35 10 3 0]
puts [scan35 10 3 0]
foreach ap {0 1 2} {
 scan35 10 4 [expr {($ap<<24)|240}]
 scan35 11 7 0
 scan35 10 7 0
 puts "$ap [scan35 10 3 0] [scan35 10 3 0]"
}
finish
