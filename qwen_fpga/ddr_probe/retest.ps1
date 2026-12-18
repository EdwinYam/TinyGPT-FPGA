param([Parameter(Mandatory)][ValidateSet('fabric','burst')][string]$Image)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$q='C:/intelFPGA_lite/20.1/quartus'
$sof="../../d3/$Image.sof"
if(!(Test-Path $sof)){throw 'no image'}
$sta=Get-Content "../../d3/$Image.sta.summary" -Raw
if($sta -match 'Slack : -' -or $sta -notmatch 'divclk'){throw 'timing'}
$ids=& "$q/bin64/jtagconfig.exe"
if(($ids -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'check cable'}
function Invoke-ProbeStage($step){
 & "$q/bin64/quartus_stp.exe" -t "$step.tcl" *> "$Image-$step.log"
 if($LASTEXITCODE){throw "$step failed"}
}
Invoke-ProbeStage disable
& "$q/bin64/quartus_pgm.exe" -m JTAG -c 1 -o "p;$sof@2" *> "$Image-pgm.log"
if($LASTEXITCODE){throw 'Programming failed'}
Invoke-ProbeStage enable
$script=if($Image -eq 'fabric'){'bench.tcl'}else{'burst.tcl'}
& "$q/sopc_builder/bin/system-console.exe" "--script=$script" *> "$Image.log"
Get-Content "$Image.log" -Tail 13
if(@(Select-String 'PASS bytes=' "$Image.log").Count -ne 6){throw 'Benchmark incomplete'}
Invoke-ProbeStage cross
