$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 New-Item -Force -ItemType Directory build,tmp|Out-Null
 $env:TEMP=$env:TMP=(Resolve-Path tmp).Path
 if(!(Get-Command g++ -ErrorAction SilentlyContinue)){
  $env:Path="C:/intelFPGA_lite/20.1/modelsim_ase/gcc-4.2.1-mingw32vc12/bin;"+$env:Path
 }
 & g++ -O2 -Wall ../xpu0/runtime/runtime.cpp ../xpu0/runtime/transport.cpp persistent/worker.cpp -o build/resident.exe
 if($LASTEXITCODE){throw 'resident worker'}
} finally {Pop-Location}
