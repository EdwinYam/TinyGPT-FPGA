onerror {quit -force -code 1}
if {![file isdirectory work]} {vlib work}
vlog -sv rtl/gemv_mac16.sv rtl/attention_divider.sv rtl/tinygpt_core.sv rtl/tinygpt_cycle_profile_tb.sv
set test_args {}
if {[info exists env(TINYGPT_FULL)]} {set test_args +full}
vsim -onfinish stop -voptargs=+acc work.tinygpt_cycle_profile_tb {*}$test_args
run -all
if {[examine -radix unsigned /tinygpt_cycle_profile_tb/test_passed] ne "1"} {quit -force -code 1}
quit -force -code 0
