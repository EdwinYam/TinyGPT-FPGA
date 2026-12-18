project_open seq8
create_timing_netlist -model slow
read_sdc
update_timing_netlist
report_timing -setup -npaths 15 -detail summary -file paths8.txt
delete_timing_netlist
project_close
