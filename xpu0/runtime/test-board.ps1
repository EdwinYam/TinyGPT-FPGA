$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 ./build.ps1
 $env:TEMP=$env:TMP=(Resolve-Path tmp).Path
 & ./build/demo.exe --board *> build/board.log
 $status=$LASTEXITCODE
 $summary=Get-Content build/board.log | Select-String '^(PASS|CPU |serial |overlap |train |loss |inference |FAIL)' | ForEach-Object Line
 $summary
 if($status -or !($summary -match '^PASS 3128')){throw 'see build/board.log'}
 $ref=@(Import-Csv ../data/outputs.csv|Where-Object name -eq 'train'|ForEach-Object {[int]$_.value})
 $actual=@(Import-Csv build/train.csv|ForEach-Object {[int]$_.raw})
 if($ref.Count -ne 56 -or ($actual -join ',') -ne ($ref -join ',')){throw 'training archive mismatch'}
 'PASS 56 archived XPU-0 training words'
}finally {Pop-Location}
