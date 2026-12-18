$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
while(Get-Process quartus_sh -ErrorAction SilentlyContinue){Start-Sleep -Seconds 4}
if((Get-Item fast8.sof).LastWriteTime -le (Get-Item context8.sv,fastdec.sv|Sort-Object LastWriteTime -Descending|Select-Object -First 1).LastWriteTime){throw 'stale sof'}
Get-Content fast8.sta.summary -First 7
if((Import-Csv fast/ref.csv).Count -ne 189){throw 'missing references'}
./fasttest.ps1 -Program
& "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe" fastmetrics.py
if($LASTEXITCODE){throw 'mismatch'}

