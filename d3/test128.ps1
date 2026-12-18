param([switch]$Program,[string]$Revision='ddr128')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$q='C:/intelFPGA_lite/20.1/quartus'
if($Revision -notin 'ddr128'){throw 'Unknown revision'}
if($Program){
 if(!(Select-String 'Quartus Prime Shell was successful' ddr128.log)){throw 'compilation not complete'}
 $sta=Get-Content ddr128.sta.summary -Raw
 if(!$sta -or $sta -match 'Slack : -' -or $sta -notmatch 'divclk'){throw 'check timing'}
 $ids=& "$q/bin64/jtagconfig.exe"
 if(($ids -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'check cable'}
 & "$q/bin64/quartus_stp.exe" -t checkrescue.tcl *> ddr128-before.log
 if($LASTEXITCODE -or !(Select-String 'PASS DDR' ddr128-before.log)){throw 'Missing DDR weights'}
 Push-Location ../qwen_fpga/ddr_probe
 try {
 & "$q/bin64/quartus_stp.exe" -t disable.tcl *> ddr128-disable.log
 if($LASTEXITCODE){throw 'disable failed'}
 & "$q/bin64/quartus_pgm.exe" -m JTAG -c 1 -o "p;../../d3/$Revision.sof@2" *> ddr128-pgm.log
 if($LASTEXITCODE){throw 'program failed'}
 & "$q/bin64/quartus_stp.exe" -t enable.tcl *> ddr128-enable.log
 if($LASTEXITCODE){throw 'enable failed'}
 } finally {Pop-Location}
}
& "$q/sopc_builder/bin/system-console.exe" --script=bench128.tcl *> bench128.log
Get-Content bench128.log -Tail 11
if(!(Select-String '^COMPLETE' bench128.log)){throw 'incomplete'}



