$ErrorActionPreference='Stop'
Push-Location "$PSScriptRoot/build/v03m"
try {
 if(!(Test-Path work)){vlib work}
 vlog -sv local_sram.sv engine.sv xpu.sv ../../queue/queue.sv ../../queue/tb.sv
 if($LASTEXITCODE){throw 'vlog'}
 vsim -c tb -do "run -all; quit -f" *> ../../data/v03/rtl.log
 Get-Content ../../data/v03/rtl.log -Tail 10
 if(!(Select-String 'PASS queue' ../../data/v03/rtl.log)){throw 'simulation'}
 if(Test-Path graph.bus){
  vlog -sv ../../queue/graph_tb.sv
  if($LASTEXITCODE){throw 'graph_tb'}
  vsim -c graph_tb -do "run -all; quit -f" *> ../../data/v03/graph.log
  if(!(Select-String 'PASS 187 graph outputs' ../../data/v03/graph.log)){throw 'graph simulation'}
 }
} finally {Pop-Location}
