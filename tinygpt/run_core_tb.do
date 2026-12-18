# Compare generated characters against the golden vectors.
# Run compile.do first when using this script by itself.
onerror {quit -force -code 1}
vsim -onfinish stop -voptargs=+acc work.tinygpt_core_tb
run -all
if {[examine -radix unsigned /tinygpt_core_tb/test_passed] ne "1"} {quit -force -code 1}
quit -sim
