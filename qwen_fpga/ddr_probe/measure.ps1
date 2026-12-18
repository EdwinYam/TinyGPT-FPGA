param([switch]$Program)
$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
$q='C:/intelFPGA_lite/20.1/quartus'
if ($Program) {
 $ids=& "$q/bin64/jtagconfig.exe"
 if(($ids -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw "Check cable"}
 & "$q/bin64/quartus_pgm.exe" -m JTAG -c 1 -o "p;../../d3/fabric.sof@2" *> pgm.log
 if($LASTEXITCODE){throw "Programming failed"}
 & "$q/bin64/quartus_stp.exe" -t enable.tcl *> enable.log
 if($LASTEXITCODE){throw "Port activation failed"}
}
& "$q/sopc_builder/bin/system-console.exe" --script=bench.tcl *> bench.log
Get-Content bench.log -Tail 13
if(@(Select-String 'PASS bytes=' bench.log).Count -ne 6){throw 'Benchmark incomplete'}
