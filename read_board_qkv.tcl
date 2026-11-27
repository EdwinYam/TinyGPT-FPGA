load_package insystem_source_probe
set hardware {DE-SoC [USB-1]}
set devices [get_device_names -hardware_name $hardware]
set device [lindex $devices end]
set instances [get_insystem_source_probe_instance_info -hardware_name $hardware -device_name $device]
puts "Hardware: $hardware, device: $device, instances: $instances"
set index -1
foreach instance $instances {
    if {[lindex $instance end] eq "QKV0"} {
        set index [lindex $instance 0]
    }
}
if {$index < 0} { error "QKV0 probe missing" }
start_insystem_source_probe -hardware_name $hardware -device_name $device
set result [catch {read_probe_data -instance_index $index -value_in_hex} status]
end_insystem_source_probe
if {$result} { error $status }
scan $status %x word
puts [format "Probe QKV0: 0x%s done=%d pass=%d fail=%d rows=%d" $status [expr {($word >> 9) & 1}] [expr {($word >> 8) & 1}] [expr {($word >> 7) & 1}] [expr {$word & 127}]]
if {![string equal -nocase $status "53540360"]} { error "Board QKV test did not pass" }


