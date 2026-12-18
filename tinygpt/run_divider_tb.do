# Verify divider arithmetic and timing directly.
# Run compile.do first when using this script by itself.
onerror {quit -force -code 1}
vsim -onfinish stop -voptargs=+acc work.attention_divider_tb
run -all
if {[examine -radix unsigned /attention_divider_tb/test_passed] ne "1"} {quit -force -code 1}
quit -sim
