param([switch]$Program,[string]$Revision='block')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$q='C:/intelFPGA_lite/20.1/quartus'
if($Revision -notin 'block','blockslow','blockpipe'){throw 'Unknown revision'}
if($Program){
 $ids=& "$q/bin64/jtagconfig.exe"
 if(($ids -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'check cable'}
 & "$q/bin64/quartus_stp.exe" -t checkmem.tcl *> block-before.log
 if($LASTEXITCODE -or !(Select-String 'PASS DDR' block-before.log)){throw 'Missing DDR weights'}
 Push-Location ../qwen_fpga/ddr_probe
 try {
 & "$q/bin64/quartus_stp.exe" -t disable.tcl *> block-disable.log
 if($LASTEXITCODE){throw 'disable failed'}
 & "$q/bin64/quartus_pgm.exe" -m JTAG -c 1 -o "p;../../d3/$Revision.sof@2" *> block-pgm.log
 if($LASTEXITCODE){throw 'program failed'}
 & "$q/bin64/quartus_stp.exe" -t enable.tcl *> block-enable.log
 if($LASTEXITCODE){throw 'enable failed'}
 } finally {Pop-Location}
}
& "$q/sopc_builder/bin/system-console.exe" --script=blockbench.tcl *> blockbench.log
Get-Content blockbench.log -Tail 12
if(!(Select-String '^COMPLETE' blockbench.log)){throw 'benchmark incomplete'}
foreach($p in 0,1){
 $ref=(Get-FileHash "expected$p.bin").Hash
 foreach($r in 0..4){
  if((Get-FileHash "real${p}_$r.bin").Hash -ne $ref){throw "Mismatch position $p round $r"}
 }
 Copy-Item "real${p}_0.bin" "real$p.bin" -Force
 "PASS pos $p 5x20224 outputs $ref"
}
