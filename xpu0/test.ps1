$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if(!(Test-Path work)){vlib work}
vlog -sv engine.sv xpu.sv tb.sv
if($LASTEXITCODE){throw 'vlog'}
vsim -c tb -do "run -all; quit -f" *> build/sim.log
Get-Content build/sim.log -Tail 17
if(!(Select-String 'PASS ALL 3197' build/sim.log)){throw 'simulation'}
