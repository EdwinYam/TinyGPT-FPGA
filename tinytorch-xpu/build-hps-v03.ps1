$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 $env:TEMP=$env:TMP=(Resolve-Path tmp).Path
 New-Item -Force -ItemType Directory build/lw | Out-Null
 Copy-Item ../qwen_fpga/ddr_probe/memsys.qsys,build/v03m/engine.sv,build/v03m/xpu.sv,queue/queue.sv,queue/hps_top.sv,queue/hps.tcl build/lw
 Set-Location build/lw
 $bin='C:/intelFPGA_lite/20.1/quartus/sopc_builder/bin'
 & "$bin/qsys-script.exe" '--search-path=.,$' --script=hps.tcl *> script.log
 if($LASTEXITCODE){Get-Content script.log -Tail 12;throw 'qsys-script'}
 & "$bin/qsys-generate.exe" '--search-path=.,$' hps_queue.qsys --synthesis=VERILOG *> generate.log
 if($LASTEXITCODE){
  if(!(Select-String 'generate_hps_sdram.tcl' generate.log)){throw 'qsys-generate'}
  Write-Warning 'Full HPS DDR generation failed. Using only the generated FPGA interface with SPL-managed DDR.'
 }
 Copy-Item script.log,generate.log ../../data/v03
 & ../../wrap-hps-v03.ps1
} finally {Pop-Location}
