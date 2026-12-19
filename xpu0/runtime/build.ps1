$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 New-Item -Force -ItemType Directory build,tmp|Out-Null
 $env:TEMP=$env:TMP=(Resolve-Path tmp).Path
 if(!(Get-Command g++ -ErrorAction SilentlyContinue)){
  $env:Path="C:/intelFPGA_lite/20.1/modelsim_ase/gcc-4.2.1-mingw32vc12/bin;"+$env:Path
 }
 & g++ -Wall -O2 runtime.cpp transport.cpp demo.cpp -o build/demo.exe
 if($LASTEXITCODE){throw 'runtime build failed'}
 & ./build/demo.exe
 if($LASTEXITCODE){throw 'host tests failed'}
} finally {Pop-Location}
