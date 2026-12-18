$d='tools/upds/$R0/DE1-SoC/DE1-SoC_Computer/verilog'
$src=Get-Content "$d/DE1_SoC_Computer.v"
'module board(input wire CLOCK_50,' | Set-Content board.sv
(($src | Where-Object {$_ -match '^(input|output|inout).*HPS_DDR3'}) -join "`n").TrimEnd(';').Replace(';',',') | Add-Content board.sv
');
wire clk,locked;
altera_pll #(.reference_clock_frequency("50.0 MHz"),.operation_mode("direct"),
.number_of_clocks(1),.output_clock_frequency0("100.000000 MHz"),.pll_type("General"))
pll(.refclk(CLOCK_50),.rst(1''b0),.outclk(clk),.locked(locked),.fbclk(1''b0));' | Add-Content board.sv
(Get-Content ../board.sv)[2..12] -replace "boot\[6:0\],1'b1","boot[6:0],locked" -replace 'sel\?memdata:status','status' | Add-Content board.sv
Get-Content logic.inc | Add-Content board.sv
$src | Where-Object {$_ -match '^\s*\.memory_'} | Add-Content board.sv
Get-Content ports.inc | Add-Content board.sv
