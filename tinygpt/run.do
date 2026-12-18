# Build once and run the testbenches in batch mode.
onerror {quit -force -code 1}
do compile.do
do run_divider_tb.do
do run_core_tb.do
do run_de1_tb.do
do run_mac_tb.do
do run_qkv_tb.do
quit -force -code 0
