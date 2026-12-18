load_package insystem_source_probe
set hardware {DE-SoC [USB-1]}
set device [lindex [get_device_names -hardware_name $hardware] end]
foreach inst [get_insystem_source_probe_instance_info -hardware_name $hardware -device_name $device] {
 if {[lindex $inst 3] eq "SDRM"} {set idx [lindex $inst 0]}
}
start_insystem_source_probe -hardware_name $hardware -device_name $device
for {set r 0} {$r<10} {incr r} {
 set bit [expr {$r%2}]
 write_source_data -instance_index $idx -value $bit -value_in_hex
 after 300
 set raw [read_probe_data -instance_index $idx -value_in_hex]
 puts "RESULT,$r,$raw"
}
end_insystem_source_probe

