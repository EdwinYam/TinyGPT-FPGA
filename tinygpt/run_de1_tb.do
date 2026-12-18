# Exercise the board controls and marquee.
# Run compile.do first when using this script by itself.
onerror {quit -force -code 1}
vsim -onfinish stop -voptargs=+acc work.tinygpt_de1_tb
run -all
if {[examine -radix unsigned /tinygpt_de1_tb/test_passed] ne "1"} {quit -force -code 1}
quit -sim
