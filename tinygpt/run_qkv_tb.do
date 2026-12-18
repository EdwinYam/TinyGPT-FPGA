# Check board self-test autostart and manual rerun.
# Run compile.do first when using this script by itself.
onerror {quit -force -code 1}
vsim -onfinish stop -voptargs=+acc work.qkv_board_test_tb
run -all
if {[examine -radix unsigned /qkv_board_test_tb/test_passed] ne "1"} {quit -force -code 1}
quit -sim
