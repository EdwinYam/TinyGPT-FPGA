$ErrorActionPreference='Stop'
while(Get-Process quartus_sh -ErrorAction SilentlyContinue){Start-Sleep -Seconds 5}
if((Get-Item off16.sof).LastWriteTime -le (Get-Item odec.sv).LastWriteTime){throw 'stale sof'}
Get-Content off16.sta.summary -First 7
./off16test.ps1 -Program *> official/verify.log
Get-Content official/verify.log -Tail 3
& "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe" official_board.py
if($LASTEXITCODE){throw 'board'}
./offwall.ps1
