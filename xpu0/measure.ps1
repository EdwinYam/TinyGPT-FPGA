param([switch]$Program)
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 New-Item -Force -ItemType Directory tmp,data,build|Out-Null
 $env:TEMP=$env:TMP=(Resolve-Path tmp).Path
 $q='C:/intelFPGA_lite/20.1/quartus'
 if($Program){
  $sof=Get-Item build/xpu0.sof
  $timing=Get-Content build/xpu0.sta.summary -Raw
  if($timing -notmatch 'CLOCK_50' -or $timing -match 'Slack\s*:\s*-' -or !(Select-String 'Quartus Prime Shell was successful' build/compile.log)){throw 'build or timing failed'}
  foreach($name in 'engine.sv','xpu.sv','board.sv','xpu0.qsf','board.sdc'){
   if((Get-FileHash $name).Hash -ne (Get-FileHash "build/$name").Hash -or (Get-Item "build/$name").LastWriteTime -gt $sof.LastWriteTime){throw "stale build $name"}
  }
  $chain=& "$q/bin64/jtagconfig.exe"
  if(($chain -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'cable'}
  Push-Location ../qwen_fpga/ddr_probe
  try {
   & "$q/bin64/quartus_stp.exe" -t disable.tcl *> "$PSScriptRoot/build/disable.log"
   if($LASTEXITCODE -or !(Select-String 'reset 0x' "$PSScriptRoot/build/disable.log")){throw 'HPS not halted or port disable failed'}
  } finally {Pop-Location}
  & "$q/bin64/quartus_pgm.exe" -m JTAG -c 1 -o "p;build/xpu0.sof@2" *> build/program.log
  if($LASTEXITCODE){throw 'program failed'}
 }
 & "$q/sopc_builder/bin/system-console.exe" --script=capture.tcl *> build/capture.log
 Get-Content build/capture.log -Tail 12
 if(!(Select-String '^COMPLETE 3197' build/capture.log)){throw 'board test failed'}
} finally {Pop-Location}
