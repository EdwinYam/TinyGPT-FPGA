source common.tcl
master_write_32 $m 16 {0}
master_write_from_file $m ../qwen_fpga/weights.bin 0x20000000
puts "upload stats [master_read_32 $m 20 2]"
master_write_from_file $m ../qwen_fpga/act.bin 131072
runjob 0 896 896
puts "sample [master_read_32 $m 65536 4]"
master_read_to_file $m quick.bin 65536 3584
close_service master $m
