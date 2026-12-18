param([switch]$Compile,[switch]$Program)
$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
$q="C:/intelFPGA_lite/20.1/quartus"
$env:Path="$q/bin64;$q/sopc_builder/bin;$env:Path"
if($Compile){
 if(!(Test-Path bridge/synthesis/bridge.qip)){
  qsys-script --script=bridge.tcl
  if($LASTEXITCODE){throw "Qsys setup failed"}
  qsys-generate bridge.qsys --synthesis=VERILOG
  if($LASTEXITCODE){throw "Qsys generation failed"}
 }
 quartus_sh --flow compile board
 if($LASTEXITCODE){throw "Compile failed"}
}
if($Program){
 $chain=jtagconfig
 if(($chain -join " ") -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw "Check JTAG chain"}
 quartus_pgm -m JTAG -c 1 -o "p;board.sof@2"
 if($LASTEXITCODE){throw "Programming failed"}
}
system-console --script=bench.tcl 2>&1 | Tee-Object -FilePath repeat.log
if($LASTEXITCODE -or @(Select-String 'PASS 896/896' repeat.log).Count -ne 7){throw "Benchmark incomplete"}


