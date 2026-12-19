param([switch]$Program)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$env:TEMP=$env:TMP=(Resolve-Path tmp).Path
$q='C:/intelFPGA_lite/20.1/quartus'
function Invoke-D4Tool($tool,$log,$arguments){
 & "$q/bin64/$tool.exe" @arguments *> "$PSScriptRoot/build/$log.log"
 if($LASTEXITCODE){throw "$tool failed, see $log.log"}
}
if($Program){
 $timing=Get-Content build/d4.sta.summary -Raw
 if($timing -notmatch 'divclk' -or $timing -match 'Slack\s*:\s*-' -or !(Select-String 'Quartus Prime Shell was successful' build/compile.log)){throw 'build or timing failed'}
 $sof=Get-Item build/d4.sof
 foreach($f in Get-Item profiler.svh,build/dec128.sv,build/context128.sv){if($f.LastWriteTime -gt $sof.LastWriteTime){throw 'stale build'}}
 $chain=& "$q/bin64/jtagconfig.exe"
 if(($chain -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'cable'}
 Invoke-D4Tool quartus_stp check @('-t','../d3/checkrescue.tcl')
 if(!(Select-String 'PASS DDR' build/check.log)){throw 'DDR'}
 Push-Location ../qwen_fpga/ddr_probe
 try {
  Invoke-D4Tool quartus_stp disable @('-t','disable.tcl')
  Invoke-D4Tool quartus_pgm program @('-m','JTAG','-c','1','-o',"p;$($sof.FullName.Replace('\','/'))@2")
  Invoke-D4Tool quartus_stp enable @('-t','enable.tcl')
 } finally {Pop-Location}
}
New-Item -Force -ItemType Directory data | Out-Null
& "$q/sopc_builder/bin/system-console.exe" --script=capture.tcl *> build/capture.log
if(!(Select-String '^COMPLETE' build/capture.log)){throw 'capture failed'}

