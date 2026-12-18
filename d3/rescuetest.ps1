param([switch]$Program,[string]$Revision='fast8')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$q='C:/intelFPGA_lite/20.1/quartus'
if($Revision -notin 'fast8'){throw 'Unknown revision'}
if($Program){
 if(!(Select-String 'Quartus Prime Shell was successful' fast8.log)){throw 'compilation not complete'}
 $sta=Get-Content fast8.sta.summary -Raw
 if(!$sta -or $sta -match 'Slack : -' -or $sta -notmatch 'divclk'){throw 'check timing'}
 $ids=& "$q/bin64/jtagconfig.exe"
 if(($ids -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'check cable'}
 & "$q/bin64/quartus_stp.exe" -t checkrescue.tcl *> rescue-before.log
 if($LASTEXITCODE -or !(Select-String 'PASS DDR' rescue-before.log)){throw 'Missing DDR weights'}
 Push-Location ../qwen_fpga/ddr_probe
 try {
 & "$q/bin64/quartus_stp.exe" -t disable.tcl *> fast8-disable.log
 if($LASTEXITCODE){throw 'disable failed'}
 & "$q/bin64/quartus_pgm.exe" -m JTAG -c 1 -o "p;../../d3/$Revision.sof@2" *> fast8-pgm.log
 if($LASTEXITCODE){throw 'program failed'}
 & "$q/bin64/quartus_stp.exe" -t enable.tcl *> fast8-enable.log
 if($LASTEXITCODE){throw 'enable failed'}
 } finally {Pop-Location}
}
& "$q/sopc_builder/bin/system-console.exe" --script=rescuebench.tcl *> rescuebench.log
Get-Content rescuebench.log -Tail 11
if(!(Select-String '^COMPLETE' rescuebench.log)){throw 'incomplete'}


