$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 New-Item -Force -ItemType Directory build,tmp|Out-Null
 $env:TEMP=$env:TMP=(Resolve-Path tmp).Path
 Set-Location build
 if(!(Test-Path bridge)){Copy-Item ../../d4/build/bridge . -Recurse}
 Copy-Item ../*.sv,../*.qsf,../*.sdc .
 'PROJECT_REVISION = "xpu0"'|Set-Content xpu0.qpf
 & C:/intelFPGA_lite/20.1/quartus/bin64/quartus_sh.exe --flow compile xpu0 *> compile.log
 if($LASTEXITCODE){throw 'compile failed'}
} finally {Pop-Location}
