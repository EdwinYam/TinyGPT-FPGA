$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 New-Item -Force -ItemType Directory build,tmp,images|Out-Null
 $env:TEMP=$env:TMP=(Resolve-Path tmp).Path
 if(!(Get-Command g++ -ErrorAction SilentlyContinue)){
  $env:Path="C:/intelFPGA_lite/20.1/modelsim_ase/gcc-4.2.1-mingw32vc12/bin;"+$env:Path
 }
 foreach($src in 'sim','examples'){
  & g++ -Wall -O2 "$src.cpp" -o "build/$src.exe"
  if($LASTEXITCODE){throw "failed $src"}
 }
 Set-Location images
 & ../build/examples.exe
 if($LASTEXITCODE){throw 'examples'}
 foreach($img in Get-ChildItem *.xpu){
  & ../build/sim.exe $img.Name "$($img.BaseName).bus"
  if($LASTEXITCODE){throw "sim failed $img"}
 }
} finally {Pop-Location}
