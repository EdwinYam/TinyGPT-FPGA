param([Parameter(Mandatory)][string]$Image)
$ErrorActionPreference='Stop'
$inputFile=(Resolve-Path -LiteralPath $Image).Path
$previous=$env:XPU0_SINGLE
Push-Location $PSScriptRoot
try {
 $env:TEMP=$env:TMP=(Resolve-Path tmp).Path
 $env:XPU0_SINGLE='1'
 & ./build/sim.exe $inputFile build/custom.bus
 if($LASTEXITCODE){throw 'functional simulation rejected this image'}
 & C:/intelFPGA_lite/20.1/quartus/sopc_builder/bin/system-console.exe --script=capture.tcl *> build/custom.log
 if(!(Select-String '^COMPLETE ' build/custom.log)){throw 'board mismatch or no XPU-0, see build/custom.log'}
 Get-Content build/board.csv
} finally {
 $env:XPU0_SINGLE=$previous
 Pop-Location
}
