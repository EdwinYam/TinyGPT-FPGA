$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 New-Item -Force -ItemType Directory build,tmp|Out-Null
 $env:TEMP=$env:TMP=(Resolve-Path tmp).Path
 Set-Location build
 foreach($ip in 'bridge','ramip'){
   if(!(Test-Path $ip)){Copy-Item "../../d4/build/$ip" . -Recurse}
 }
 Copy-Item ../../d3/*.hex,../../d3/board.sdc,../../d3/board128.sv,../../d3/ovec.sv,../*.sv .
 Copy-Item ../../d3/ddr128.qsf d5.qsf
 'PROJECT_REVISION = "d5"'|Set-Content d5.qpf
 & C:/intelFPGA_lite/20.1/quartus/bin64/quartus_sh.exe --flow compile d5 *> compile.log
 if($LASTEXITCODE){throw 'compile failed'}
} finally {Pop-Location}
