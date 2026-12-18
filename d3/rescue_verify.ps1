$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if(!(Select-String 'UPLOAD PASS' sendrescue.log) -or (Import-Csv rescue/ref.csv).Count -ne 189){throw 'incomplete'}
./rescuetest.ps1 -Program
& "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe" rescuemetrics.py
if($LASTEXITCODE){throw 'mismatch'}
& C:/intelFPGA_lite/20.1/quartus/sopc_builder/bin/system-console.exe --script=diverse.tcl *> rescue/diverse.log
& "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe" rescue_diverse.py
if($LASTEXITCODE){throw 'diverse mismatch'}
& "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe" prompt8.py "The capital of France is"
