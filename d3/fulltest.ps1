param([switch]$Program,[string]$Revision='full')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$q='C:/intelFPGA_lite/20.1/quartus'
if($Revision -notin 'full','timed'){throw 'Unknown revision'}
if($Program){
 $ids=& "$q/bin64/jtagconfig.exe"
 if(($ids -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'check cable'}
 & "$q/bin64/quartus_stp.exe" -t checkmem.tcl *> full-before.log
 if($LASTEXITCODE -or !(Select-String 'PASS DDR' full-before.log)){throw 'Missing DDR weights'}
 Push-Location ../qwen_fpga/ddr_probe
 try {
 & "$q/bin64/quartus_stp.exe" -t disable.tcl *> full-disable.log
 if($LASTEXITCODE){throw 'disable failed'}
 & "$q/bin64/quartus_pgm.exe" -m JTAG -c 1 -o "p;../../d3/$Revision.sof@2" *> full-pgm.log
 if($LASTEXITCODE){throw 'program failed'}
 & "$q/bin64/quartus_stp.exe" -t enable.tcl *> full-enable.log
 if($LASTEXITCODE){throw 'enable failed'}
 } finally {Pop-Location}
}
& "$q/sopc_builder/bin/system-console.exe" --script=genbench.tcl *> genbench.log
Get-Content genbench.log -Tail 11
if(!(Select-String '^COMPLETE' genbench.log)){throw 'incomplete'}
foreach($id in 9707,785,13048,3838,12522){
 $a=Get-Content "gold24_$id.txt"
 $b=Get-Content "hw24_$id.txt"
 if((Compare-Object $a $b -SyncWindow 0) -or (Get-FileHash "final24_$id.bin").Hash -ne (Get-FileHash "hw24_$id.bin").Hash){throw "mismatch id $id"}
 "PASS $id"
}
