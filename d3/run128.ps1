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
$script=if($Quick){'quick'}elseif($Upload){'upload'}else{'resident'}
& "$q/sopc_builder/bin/system-console.exe" "--script=$script.tcl" *> "$script.log"
Get-Content "$script.log" -Tail 10
if($Quick){
 if(!(Select-String 'sample' quick.log)){throw 'no sample'}
 $b=[IO.File]::ReadAllBytes("$PWD/quick.bin")
 $ref=Get-Content ../qwen_fpga/reference.hex
 for($i=0;$i -lt 896;$i++){if([BitConverter]::ToUInt32($b,4*$i).ToString('X8') -ne $ref[$i]){throw "row $i"}}
 'PASS 896 rows'
 return
}
if(!(Select-String 'READBACK COMPLETE' "$script.log")){throw 'readback failed'}
if((Get-FileHash hw.bin).Hash -ne (Get-FileHash ../qwen_fpga/gold.bin).Hash){throw 'dot mismatch'}
'PASS 456064 rows'

