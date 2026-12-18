# Check signed and masked MAC results.
# Run compile.do first when using this script by itself.
onerror {quit -force -code 1}
vsim -onfinish stop -voptargs=+acc work.gemv_mac16_tb
run -all
if {[examine -radix unsigned /gemv_mac16_tb/test_passed] ne "1"} {quit -force -code 1}
quit -sim
