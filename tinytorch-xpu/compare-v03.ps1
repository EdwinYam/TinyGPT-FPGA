param([string]$Python='python')
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 $env:TEMP=$env:TMP=(Resolve-Path tmp).Path
 $q='C:/intelFPGA_lite/20.1/quartus/bin64'
 $b='../xpu0/build'
 $sta=Get-Content "$b/xpu0.sta.summary" -Raw
 if($sta -notmatch 'CLOCK_50' -or $sta -match 'Slack\s*:\s*-' -or !(Select-String 'Quartus Prime Shell was successful' "$b/compile.log")){throw 'old build'}
 foreach($f in 'engine.sv','xpu.sv','board.sv','xpu0.qsf','board.sdc'){
  if((Get-FileHash "../xpu0/$f").Hash -ne (Get-FileHash "$b/$f").Hash){throw 'old source mismatch'}
 }
 $chain=& "$q/jtagconfig.exe"
 if(($chain -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'unexpected chain'}
 Push-Location ../qwen_fpga/ddr_probe
 try {
  & "$q/quartus_stp.exe" -t disable.tcl *> "$PSScriptRoot/data/v03/base-disable.log"
  if($LASTEXITCODE -or !(Select-String 'reset 0x' "$PSScriptRoot/data/v03/base-disable.log")){throw 'HPS guard'}
 } finally {Pop-Location}
 & "$q/quartus_pgm.exe" -m JTAG -c 1 -o "p;$b/xpu0.sof@2" *> data/v03/base-program.log
 if($LASTEXITCODE){throw 'v02 programming failed'}
 try {
  & $Python queue_baseline.py
  if($LASTEXITCODE){throw 'baseline'}
 } finally { & ./program-v03.ps1 }
} finally {Pop-Location}
