param([switch]$Program,[string]$Revision='off16')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$q='C:/intelFPGA_lite/20.1/quartus'
if($Revision -notin 'off16'){throw 'Unknown revision'}
if($Program){
 if(!(Select-String 'Quartus Prime Shell was successful' off16.log)){throw 'compilation not complete'}
 $sta=Get-Content off16.sta.summary -Raw
 if(!$sta -or $sta -match 'Slack : -' -or $sta -notmatch 'divclk'){throw 'check timing'}
 $ids=& "$q/bin64/jtagconfig.exe"
 if(($ids -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'check cable'}
 & "$q/bin64/quartus_stp.exe" -t checkoff16.tcl *> off16-before.log
 if($LASTEXITCODE -or !(Select-String 'PASS DDR' off16-before.log)){throw 'Missing DDR weights'}
 Push-Location ../qwen_fpga/ddr_probe
 try {
 & "$q/bin64/quartus_stp.exe" -t disable.tcl *> off16-disable.log
 if($LASTEXITCODE){throw 'disable failed'}
 & "$q/bin64/quartus_pgm.exe" -m JTAG -c 1 -o "p;../../d3/$Revision.sof@2" *> off16-pgm.log
 if($LASTEXITCODE){throw 'program failed'}
 & "$q/bin64/quartus_stp.exe" -t enable.tcl *> off16-enable.log
 if($LASTEXITCODE){throw 'enable failed'}
 } finally {Pop-Location}
}
& "$q/sopc_builder/bin/system-console.exe" --script=off16bench.tcl *> off16bench.log
Get-Content off16bench.log -Tail 11
if(!(Select-String '^COMPLETE' off16bench.log)){throw 'incomplete'}
foreach($id in ((Import-Csv awq_g128.csv).id+(Import-Csv holdout/awq_g128.csv).id)){
 $a=Get-Content "official/gold_$id.txt"
 $b=Get-Content "official/hw_$id.txt"
 if((Compare-Object $a $b -SyncWindow 0) -or (Get-FileHash "official/final_$id.bin").Hash -ne (Get-FileHash "official/hw_$id.bin").Hash){throw "mismatch id $id"}
 "PASS $id"
}


