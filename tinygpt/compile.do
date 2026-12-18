# Compile the RTL and testbenches from the project root.
onerror {quit -force -code 1}
if {![file isdirectory work]} {vlib work}
vlog -sv rtl/gemv_mac16.sv rtl/attention_divider.sv rtl/attention_divider_tb.sv rtl/tinygpt_core.sv rtl/tinygpt_core_tb.sv rtl/tinygpt_de1.sv rtl/seg7.sv rtl/ascii_seg7.sv rtl/story_marquee.sv rtl/tinygpt_de1_tb.sv rtl/gemv_mac16_tb.sv
vlog -sv +define+QKV_SIM rtl/qkv_board_test.sv rtl/qkv_board_test_tb.sv
