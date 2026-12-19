param([string]$Lab)
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
New-Item -Force -ItemType Directory build,tmp | Out-Null
$env:TEMP=$env:TMP=(Resolve-Path tmp).Path
Set-Location build
foreach($ip in 'bridge','ramip'){
 if(!(Test-Path $ip)){Copy-Item "$Lab/d3/$ip" . -Recurse}
}
Copy-Item ../../d3/*.hex,../../d3/board.sdc,../../d3/board128.sv,../../d3/ovec.sv,../../d3/shared128.sv .
Copy-Item ../../d3/ddr128.qsf d4.qsf
'PROJECT_REVISION = "d4"' | Set-Content d4.qpf
$ctx=Get-Content ../../d3/context128.sv -Raw
$ctx.Replace('products);','products,output wire prof_mac,prof_read);').Replace('endmodule',"assign prof_mac=st==DOT || st==SUM; assign prof_read=st==READ;`nendmodule") | Set-Content context128.sv
$src=Get-Content ../../d3/dec128.sv -Raw
$src=$src.Replace('context128 causal','wire attmac,attread; context128 causal').Replace('rhs,products);','rhs,products,attmac,attread);')
$src=$src.Replace('state==ATT,lhs,rhs,products,attmac,attread);','state==ATT,lhs,rhs,products);')
$src=$src -replace '(5:stat<=maxima.*?\s+default:;\s+endcase)', '$1 if(addr[17:8]==10''h010) stat<=prof_count[addr[7:2]];'
$src=$src.Replace(' logic sel;', ' logic sel; logic [31:0] prof_count[0:63];')
$src.Replace('endmodule',(Get-Content ../profiler.svh -Raw)+"`nendmodule")|Set-Content dec128.sv
if(!(Select-String 'stat<=prof_count' dec128.sv)){throw 'decode hook'}
& C:/intelFPGA_lite/20.1/quartus/bin64/quartus_sh.exe --flow compile d4 *> compile.log
if($LASTEXITCODE){throw 'compile failed'}

} finally { Pop-Location }
