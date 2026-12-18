load_package insystem_source_probe
set hardware {DE-SoC [USB-1]}
set device [lindex [get_device_names -hardware_name $hardware] end]
foreach inst [get_insystem_source_probe_instance_info -hardware_name $hardware -device_name $device] {
 if {[lindex $inst 3] eq "SDRM"} {set idx [lindex $inst 0]}
}
start_insystem_source_probe -hardware_name $hardware -device_name $device
set file [open [lindex $argv 1] r]
set start 0
set load 0
after 100
for {set r 0} {$r<5} {incr r} {
 for {set a 0} {$a<88} {incr a} {
  if {[gets $file data]!=32} { error "activation input" }
  set load [expr {1-$load}]
  set ctl [expr {($start<<8) | ($load<<7) | $a}]
  write_source_data -instance_index $idx -value [format "%04x%s" $ctl $data] -value_in_hex
 }
 for {set shape 0} {$shape<3} {incr shape} {
  set start [expr {1-$start}]
  set ctl [expr {($shape<<9) | ($start<<8) | ($load<<7)}]
  write_source_data -instance_index $idx -value [format "%04x%032x" $ctl 0] -value_in_hex
  after 20
  set blocks [expr {$shape==1?44:16}]
  for {set a 0} {$a<$blocks} {incr a} {
   write_source_data -instance_index $idx -value [format "%04x%032x" [expr {$ctl+$a}] 0] -value_in_hex
   after 1
   set raw [read_probe_data -instance_index $idx -value_in_hex]
   puts "OUT,$r,$shape,$a,$raw"
  }
 }
}
close $file
end_insystem_source_probe
