load_package insystem_source_probe
set hardware {DE-SoC [USB-1]}
set device [lindex [get_device_names -hardware_name $hardware] end]
foreach inst [get_insystem_source_probe_instance_info -hardware_name $hardware -device_name $device] {
 if {[lindex $inst 3] eq "SDRM"} {set idx [lindex $inst 0]}
}
start_insystem_source_probe -hardware_name $hardware -device_name $device
set n [lindex $argv 0]
for {set r 0} {$r<5} {incr r} {
 set bit [expr {$r%2}]
 write_source_data -instance_index $idx -value $bit -value_in_hex
 after 350
 for {set t 0} {$t<$n} {incr t} {
  set select [expr {2*$t+$bit}]
  write_source_data -instance_index $idx -value $select -value_in_hex
  after 10
  set raw [read_probe_data -instance_index $idx -value_in_hex]
  puts "RESULT,$r,$t,$raw"
 }
}
end_insystem_source_probe
