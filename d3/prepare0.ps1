$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$src=Join-Path $PSScriptRoot '../qwen_fpga'
$bf=[IO.BinaryReader]::new([IO.File]::OpenRead("$src/model.safetensors"))
$off=$bf.ReadInt64()+8
$bin=[IO.BinaryReader]::new([IO.File]::OpenRead("$src/qwen.bin"))
$rom=[int[]]::new(17408); $bias=[int[]]::new(2048); $lut=[int[]]::new(4096)
function ReadBf($r){[int][math]::Round([BitConverter]::Int32BitsToSingle(([int]$r.ReadUInt16() -shl 16))*65536.0)}
foreach($t in 0,1){
 $bf.BaseStream.Position=$off+@(9707,1879)[$t]*1792
 for($i=0;$i -lt 896;$i++){$rom[14600+$t*896+$i]=ReadBf $bf}
}
$bf.Close()
$bin.BaseStream.Position=246980608
for($i=0;$i -lt 1792;$i++){$rom[12800+$i]=ReadBf $bin}
foreach($p in 896,0,1024){
 $len=if($p -eq 0){896}else{128}
 for($i=0;$i -lt $len;$i++){$bias[$p+$i]=ReadBf $bin}
}
for($i=0;$i -lt 64;$i++){
 $a=[math]::Pow(1000000,-($i%32)/32.0)
 $rom[16448+$i]=[math]::Round(65536*[math]::Cos($a))
 $bias[1152+$i]=[math]::Round(65536*[math]::Sin($a)*[math]::Sign($i-31.5))
}
for($i=0;$i -lt 4096;$i++){$lut[$i]=[math]::Round(65536/(1+[math]::Exp((2048-$i)/128.0)))}
$prog=[Collections.Generic.List[string]]::new()
function EmitOp($op,$a,$b,$d,$p,$n){
 $prog.Add(('{0:X2}{1:X4}{2:X4}{3:X4}{4:X6}{5:X4}' -f [int]$op,[int]$a,[int]$b,[int]$d,[int]$p,[int]$n))
}
function ProjectRow($name,$d,$p){
 $line=Get-Content "$src/layout.txt" | Where-Object {$_.StartsWith("model.layers.0.$name"+"_proj.weight ")}
 $v=$line.Split(' ');$n=[int]$v[2]
 $bin.BaseStream.Position=247123712+[int]$v[4]
 for($i=0;$i -lt $n;$i++){$rom[$p+$i]=[math]::Round($bin.ReadSingle()*16777216.0)}
 EmitOp 15 ([int]$v[3]/128) 0 $d ([int]$v[1]/32) $n
 EmitOp 5 $d 0 $d $p $n
}
function QuantVec($a,$d,$n){
 EmitOp 3 $a 0 0 0 $n
 EmitOp 4 $a 0 $d 0 $n
}
EmitOp 0 0 0 0 14600 896
EmitOp 1 0 0 0 0 896
EmitOp 2 0 0 896 12800 896
QuantVec 896 1792 896
ProjectRow 'self_attn.q' 2688 0
ProjectRow 'self_attn.k' 3584 896
ProjectRow 'self_attn.v' 3712 1024
EmitOp 6 2688 2688 3840 16448 896
EmitOp 6 3584 3584 4736 16448 128
EmitOp 7 4736 4864 20000 0 128
for($h=0;$h -lt 14;$h++){
 $g=64*[math]::Floor($h/7)
 EmitOp 8 (3840+$h*64) (20000+$g) 0 0 64
 EmitOp 9 (3712+$g) (4992+$g) (5120+$h*64) 0 64
}
EmitOp 10 4736 0 4864 0 128
EmitOp 10 3712 0 4992 0 128
QuantVec 5120 20480 896
ProjectRow 'self_attn.o' 6016 1152
EmitOp 11 0 6016 6912 0 896
EmitOp 1 6912 0 0 0 896
EmitOp 2 6912 0 7808 13696 896
QuantVec 7808 20480 896
ProjectRow 'mlp.gate' 8704 2048
ProjectRow 'mlp.up' 13568 6912
EmitOp 12 8704 13568 8704 0 4864
QuantVec 8704 20480 4864
ProjectRow 'mlp.down' 18432 11776
EmitOp 11 6912 18432 19328 0 896
EmitOp 255 0 0 0 0 0
$bin.Close()
$prog | Set-Content program.hex -Encoding ascii
$rom | ForEach-Object {$_.ToString('X8')} | Set-Content coef.hex -Encoding ascii
$bias | ForEach-Object {$_.ToString('X8')} | Set-Content bias.hex -Encoding ascii
$lut | ForEach-Object {$_.ToString('X8')} | Set-Content sigmoid.hex -Encoding ascii
