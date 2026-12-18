param([Parameter(Mandatory)][ValidateRange(0,151935)][int]$Id)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$env:QWEN_SINGLE_ID=[string]$Id
try {
 & C:/intelFPGA_lite/20.1/quartus/sopc_builder/bin/system-console.exe --script=single.tcl *> single.log
 $record=Get-Content single.log | Where-Object {$_ -like 'PREDICT *'} | Select-Object -Last 1
 if(!$record){throw 'Check single.log, loaded full.sof and resident DDR weights.'}
 $v=$record.Split(' ')
 if([int]$v[1] -ne $Id){throw 'Input ID mismatch'}
 ./pieces.ps1 -Ids @($Id,[int]$v[2])
 'Hardware {0:F5} ms' -f ([double]$v[3]/100000)
} finally {Remove-Item Env:QWEN_SINGLE_ID -ErrorAction SilentlyContinue}
