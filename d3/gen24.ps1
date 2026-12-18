Set-Location $PSScriptRoot
$ops=[Collections.Generic.List[string]]::new()
function Emit24($op,$a,$b,$d,$p,$n){
 $ops.Add(('{0:X2}{1:X4}{2:X4}{3:X4}{4:X6}{5:X4}' -f [int]$op,[int]$a,[int]$b,[int]$d,[int]$p,[int]$n))
}
# Fetch one Q16 embedding; the address is computed from the runtime ID.
Emit24 17 0 0 0 0 112
Emit24 0 0 0 0 0 896
Emit24 16 0 0 0 0 2048
$seq=Get-Content program.hex
$files=Get-Content ../qwen_fpga/layout.txt
$map=foreach($l in 0..23){
 $s1=($files | Where-Object {$_.StartsWith("model.layers.$l.mlp.gate_proj.weight ")}).Split(' ')[1]
 $s2=($files | Where-Object {$_.StartsWith("model.layers.$l.mlp.down_proj.weight ")}).Split(' ')[1]
 '{0:X6}{1:X6}' -f ([int]([int]$s1/32)),([int]([int]$s2/32))
}
$map | Set-Content map24.hex -Encoding ascii
foreach($i in (1,2,3,4,5,7,9)+(15..41 | Where-Object {$_%2})+(44,45,46,48,49,50,51,52,53,55,57,58,59,60,62)){
 $line=$seq[$i]
 if($line.StartsWith('0F')){
  $sc=[Convert]::ToInt32($seq[$i+1].Substring(14,6),16)
  $p=[Convert]::ToInt32($line.Substring(14,6),16)
  $line=$line.Substring(0,6)+$sc.ToString('X4')+$line.Substring(10,4)+($p-$(if($i -eq 60){6083840}else{2127104})).ToString('X6')+$line.Substring(20)
 }
 if($i -eq 62){$line=$line.Substring(0,10)+'0000'+$line.Substring(14)}
 $ops.Add($line)
}
Emit24 20 0 0 0 0 0
Emit24 16 0 0 0 7913472 112
$ops.Add($seq[1])
Emit24 2 0 0 896 0 896
$ops.Add($seq[3]);$ops.Add($seq[4])
Emit24 16 0 0 0 7913584 512
Emit24 18 7 0 0 0 4096
Emit24 22 0 0 0 0 0
Emit24 255 0 0 0 0 0
while($ops.Count -lt 64){Emit24 255 0 0 0 0 0}
$ops | Set-Content prog24.hex -Encoding ascii
