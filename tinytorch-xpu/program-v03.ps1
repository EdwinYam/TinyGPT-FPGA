$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 $env:TEMP=$env:TMP=(Resolve-Path tmp).Path
 $q='C:/intelFPGA_lite/20.1/quartus/bin64'
 $b='build/v03m'
 $sof=Get-Item "$b/v03.sof"
 $sta=Get-Content "$b/v03.sta.summary" -Raw
 if($sta -notmatch 'CLOCK_50' -or $sta -match 'Slack\s*:\s*-' -or
    !(Select-String 'Quartus Prime Shell was successful' "$b/compile.log") -or
    !(Select-String 'PASS queue' data/v03/rtl.log)){throw 'compile, timing or simulation failed'}
 foreach($name in 'engine.sv','xpu.sv','queue.sv','board.sv','board.sdc','v03.qsf'){
  if((Get-Item "$b/$name").LastWriteTime -gt $sof.LastWriteTime){throw "stale $name"}
 }
 if((Get-FileHash queue/queue.sv).Hash -ne (Get-FileHash "$b/queue.sv").Hash){throw 'queue changed'}
 $chain=& "$q/jtagconfig.exe"
 if(($chain -join ' ') -notmatch '1\) DE-SoC .*4BA00477 .*02D120DD'){throw 'unexpected chain'}
 Push-Location ../qwen_fpga/ddr_probe
 try {
  & "$q/quartus_stp.exe" -t disable.tcl *> "$PSScriptRoot/data/v03/disable.log"
  if($LASTEXITCODE -or !(Select-String 'reset 0x' "$PSScriptRoot/data/v03/disable.log")){throw 'HPS must be halted and port disabled'}
 } finally {Pop-Location}
 & "$q/quartus_pgm.exe" -m JTAG -c 1 -o "p;$b/v03.sof@2" *> data/v03/program.log
 if($LASTEXITCODE -or !(Select-String 'Configuration succeeded' data/v03/program.log)){throw 'program failed'}
 (Get-FileHash $sof.FullName).Hash | Set-Content data/v03/sof.sha256
} finally {Pop-Location}
