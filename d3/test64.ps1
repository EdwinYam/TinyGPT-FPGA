$ErrorActionPreference='Stop'
$ids=(Import-Csv holdout/awq_g128.csv).id
if($ids.Count -ne 64){throw 'expected 64 ids'}
(Get-Content awqbench.tcl -Raw) -replace 'foreach id \{.*?\}',("foreach id {"+($ids -join ' ')+"}")|Set-Content bench64.tcl
$q='C:/intelFPGA_lite/20.1/quartus'
& "$q/sopc_builder/bin/system-console.exe" --script=bench64.tcl *> bench64.log
if(!(Select-String '^COMPLETE' bench64.log)){throw 'incomplete'}
foreach($id in $ids){
 $a=Get-Content "agold_$id.txt"
 $b=Get-Content "ahw_$id.txt"
 if((Compare-Object $a $b -SyncWindow 0) -or (Get-FileHash "afinal_$id.bin").Hash -ne (Get-FileHash "ahw_$id.bin").Hash){throw "mismatch id $id"}
}
"PASS 64"
