param([switch]$Program,[string]$Revision='awq')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$q='C:/intelFPGA_lite/20.1/quartus'
if($Revision -notin 'awq'){throw 'Unknown revision'}
if($Program){
 $sta=Get-Content awq.sta.summary -Raw
 if(!$sta -or $sta -match 'Slack : -' -or $sta -notmatch 'divclk'){throw 'check timing'}
 $ids=& "$q/bin64/jtagconfig.exe"
 if(($ids -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'check cable'}
 & "$q/bin64/quartus_stp.exe" -t checkawq.tcl *> awq-before.log
 if($LASTEXITCODE -or !(Select-String 'PASS DDR' awq-before.log)){throw 'Missing DDR weights'}
 Push-Location ../qwen_fpga/ddr_probe
 try {
 & "$q/bin64/quartus_stp.exe" -t disable.tcl *> awq-disable.log
 if($LASTEXITCODE){throw 'disable failed'}
 & "$q/bin64/quartus_pgm.exe" -m JTAG -c 1 -o "p;../../d3/$Revision.sof@2" *> awq-pgm.log
 if($LASTEXITCODE){throw 'program failed'}
 & "$q/bin64/quartus_stp.exe" -t enable.tcl *> awq-enable.log
 if($LASTEXITCODE){throw 'enable failed'}
 } finally {Pop-Location}
}
& "$q/sopc_builder/bin/system-console.exe" --script=awqbench.tcl *> awqbench.log
Get-Content awqbench.log -Tail 11
if(!(Select-String '^COMPLETE' awqbench.log)){throw 'incomplete'}
foreach($id in (Import-Csv awq_g128.csv).id){
 $a=Get-Content "agold_$id.txt"
 $b=Get-Content "ahw_$id.txt"
 if((Compare-Object $a $b -SyncWindow 0) -or (Get-FileHash "afinal_$id.bin").Hash -ne (Get-FileHash "ahw_$id.bin").Hash){throw "mismatch id $id"}
 "PASS $id"
}

