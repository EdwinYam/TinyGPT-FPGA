$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 New-Item -Force -ItemType Directory build/v03m,tmp,data/v03 | Out-Null
 $env:TEMP=$env:TMP=(Resolve-Path tmp).Path
 Set-Location build/v03m
 $old='../../../xpu0'
 if(!(Test-Path bridge)){Copy-Item "$old/build/bridge" . -Recurse}
 Copy-Item "$old/engine.sv","$old/board.sdc",../../queue/*.sv .
 (Get-Content "$old/board.sv") -replace 'xpu device','queue_device device' | Set-Content board.sv
 $rtl=Get-Content "$old/xpu.sv" -Raw
 $rtl=$rtl -replace '(?s)\(\* ramstyle="M10K" \*\).*?logic \[15:0\] q;', 'wire [15:0] q;'
 $rtl=$rtl -replace '(?s)always_ff @\(posedge clk\)begin\s+q<=ram\[ra\];.*?\bend\b', 'local_sram bank_ram(clk,ra,wa,we,!run?wd[15:0]:mo[g]?mres:vres,q);'
 if(!$rtl.Contains('bank_ram') -or $rtl.Contains('ram[ra]')){throw 'bank substitution failed'}
 if(!$rtl.Contains('pc<=0;err') -or !$rtl.Contains('wire [31:0] data);')){throw 'unexpected core'}
 $rtl.Replace('wire [31:0] data);','wire [31:0] data,input wire [7:0] entry_pc,output wire active,output wire [7:0] error_code,output wire [31:0] elapsed);').Replace('pc<=0;err','pc<=rst?0:entry_pc;err').Replace('endmodule','assign active=run;assign error_code=err;assign elapsed=cycles;endmodule') | Set-Content xpu.sv
 Get-Content "$old/xpu0.qsf" | Set-Content v03.qsf
 'set_global_assignment -name SYSTEMVERILOG_FILE queue.sv' | Add-Content v03.qsf
 'set_global_assignment -name SYSTEMVERILOG_FILE local_sram.sv' | Add-Content v03.qsf
 'set_global_assignment -name VERILOG_MACRO "FPGA_M10K=1"' | Add-Content v03.qsf
 'PROJECT_REVISION = "v03"'|Set-Content v03.qpf
 & C:/intelFPGA_lite/20.1/quartus/bin64/quartus_sh.exe --flow compile v03 *> compile.log
 if($LASTEXITCODE){Get-Content compile.log -Tail 15;throw 'compile failed'}
 Copy-Item v03.fit.summary,v03.sta.summary,compile.log ../../data/v03
} finally {Pop-Location}
