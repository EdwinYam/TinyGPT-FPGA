puts [get_service_types]
foreach s {processor gdbserver master device} {catch {puts "$s [get_service_paths $s]"}}
