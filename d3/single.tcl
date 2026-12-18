set id $::env(QWEN_SINGLE_ID)
if {![string is integer -strict $id] || $id<0 || $id>=151936} {error "ID outside vocabulary"}
set paths [get_service_paths master]
if {[llength $paths]!=1} {error "check cable"}
set m [lindex $paths 0]
open_service master $m
if {[master_read_32 $m 0 1]!=0x51323441} {error "wrong FPGA image"}
master_write_32 $m 0 [list $id]
after 85
for {set j 0} {$j<100} {incr j} {
 lassign [master_read_32 $m 4 13] state cycles layers head mat pc layer count best logit hash load token
 if {!$state} break
}
if {$state!=0 || $pc!=48 || $layer!=23 || $count!=151936 || $token!=$id} {error "incomplete inference"}
puts [format "PREDICT %d %d %d" $token $best $cycles]
close_service master $m
