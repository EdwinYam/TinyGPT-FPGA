package require -exact qsys 20.1
create_system bridge
set_project_property DEVICE_FAMILY "Cyclone V"
set_project_property DEVICE 5CSEMA5F31C6
add_instance j altera_jtag_avalon_master
foreach port {clk clk_reset master master_reset} {
 set_interface_property $port EXPORT_OF j.$port
}
save_system bridge.qsys
