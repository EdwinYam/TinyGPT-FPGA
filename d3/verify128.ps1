$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
while(Get-Process quartus_sh -ErrorAction SilentlyContinue){Start-Sleep -Seconds 5}
if((Get-Item ddr128.sof).LastWriteTime -le (Get-Item context128.sv,dec128.sv,shared128.sv|Sort-Object LastWriteTime -Descending|Select-Object -First 1).LastWriteTime){throw 'stale sof'}
if((Import-Csv kv128/ref.csv).Count -ne 128){throw 'missing references'}
./test128.ps1 -Program
& "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe" metrics128.py
if($LASTEXITCODE){throw 'mismatch'}
& C:/intelFPGA_lite/20.1/quartus/bin64/quartus_stp.exe -t checkkv128.tcl *> kv128/readback.log
if(!(Select-String 'PASS KV' kv128/readback.log)){throw 'KV readback failed'}
