param([switch]$Program,[switch]$Upload,[switch]$Quick)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$q='C:/intelFPGA_lite/20.1/quartus'
if($Program){
 $sta=Get-Content q128.sta.summary -Raw
 if($sta -match 'Slack : -' -or $sta -notmatch 'divclk'){throw 'check timing'}
 $ids=& "$q/bin64/jtagconfig.exe"
 if(($ids -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'check cable'}
 Push-Location ../qwen_fpga/ddr_probe
 try {
 & "$q/bin64/quartus_stp.exe" -t disable.tcl *> q128-disable.log
 if($LASTEXITCODE){throw 'disable failed'}
 & "$q/bin64/quartus_pgm.exe" -m JTAG -c 1 -o "p;../../d3/q128.sof@2" *> q128-pgm.log
 if($LASTEXITCODE){throw 'program failed'}
 & "$q/bin64/quartus_stp.exe" -t enable.tcl *> q128-enable.log
 if($LASTEXITCODE){throw 'enable failed'}
 } finally {Pop-Location}
}
& "$q/sopc_builder/bin/system-console.exe" --script=sendrescue.tcl *> sendrescue.log
Get-Content sendrescue.log -Tail 5
if(!(Select-String 'UPLOAD PASS' sendrescue.log)){throw "upload failed"}



