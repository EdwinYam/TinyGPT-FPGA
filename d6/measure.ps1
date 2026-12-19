param([switch]$Program,[switch]$Baseline)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
New-Item -Force -ItemType Directory tmp,build|Out-Null
$env:TEMP=$env:TMP=(Resolve-Path tmp).Path
$q='C:/intelFPGA_lite/20.1/quartus'
function Invoke-BoardTool($tool,$log,$arguments){
 & "$q/bin64/$tool.exe" @arguments *> "$PSScriptRoot/build/$log.log"
 if($LASTEXITCODE){throw "$tool failed, see $log.log"}
}
$env:EXPECT_BOARD=if($Baseline){'d5'}else{'d6'}

if($Program){
 $rev=$env:EXPECT_BOARD
 $out="../$rev/build"
 $timing=Get-Content "$out/$rev.sta.summary" -Raw
 if($timing -notmatch 'divclk' -or $timing -match 'Slack\s*:\s*-' -or !(Select-String 'Quartus Prime Shell was successful' "$out/compile.log")){throw 'build or timing failed'}
 $sof=Get-Item "$out/$rev.sof"
 if(!(Select-String 'Total DSP Blocks : 87 / 87' "$out/$rev.fit.summary")){throw 'DSP'}
 foreach($f in Get-Item "$out/dec128.sv","$out/context128.sv","$out/shared128.sv","$out/ovec.sv"){if($f.LastWriteTime -gt $sof.LastWriteTime){throw 'stale build'}}
 if(!$Baseline){
  foreach($name in 'async_queue.sv','schedule.hex','dec128.sv','ovec.sv','shared128.sv','context128.sv'){
   if((Get-FileHash $name).Hash -ne (Get-FileHash "$out/$name").Hash -or (Get-Item "$out/$name").LastWriteTime -gt $sof.LastWriteTime){throw "rebuild D6 for $name"}
  }
 }
 $chain=& "$q/bin64/jtagconfig.exe"
 if(($chain -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'cable'}
 Invoke-BoardTool quartus_stp check @('-t','../d3/checkrescue.tcl')
 if(!(Select-String 'PASS DDR' build/check.log)){throw 'DDR'}
 Push-Location ../qwen_fpga/ddr_probe
 try {
  Invoke-BoardTool quartus_stp disable @('-t','disable.tcl')
  Invoke-BoardTool quartus_pgm program @('-m','JTAG','-c','1','-o',"p;$($sof.FullName.Replace('\','/'))@2")
  Invoke-BoardTool quartus_stp enable @('-t','enable.tcl')
 } finally {Pop-Location}
}
New-Item -Force -ItemType Directory data | Out-Null
& "$q/sopc_builder/bin/system-console.exe" --script=capture.tcl *> build/capture.log
if(!(Select-String '^COMPLETE' build/capture.log)){throw 'capture failed'}

