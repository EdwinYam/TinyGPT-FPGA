$ErrorActionPreference='Stop'
Push-Location "$PSScriptRoot/build/lw"
try {
 Copy-Item ../../queue/hps_top.sv,../../queue/lw*.sv,../../queue/local_sram.sv,../../queue/queue.sv,../v03m/xpu.sv .
 $ip='hps_queue/synthesis/submodules/hps_queue_ARM_A9_HPS_fpga_interfaces.sv'
 if(!(Select-String 'h2f_lw_AWADDR' $ip)){throw 'missing HPS hard IP'}
 if(!(Test-Path work)){vlib work}
 vlog -sv local_sram.sv engine.sv xpu.sv queue.sv $ip lw_slave.sv hps_top.sv lw_tb.sv *> ../../data/v03/hps-wrapper.log
 if($LASTEXITCODE){throw 'HPS wrapper'}
 vsim -c lw_tb -do "run -all; quit -f" *> ../../data/v03/lw.log
 if(!(Select-String 'PASS AXI3' ../../data/v03/lw.log)){throw 'AXI simulation'}
 Get-Content ../../data/v03/lw.log -Tail 6
} finally {Pop-Location}
