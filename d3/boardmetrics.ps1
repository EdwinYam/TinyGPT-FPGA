$ErrorActionPreference='Stop'
$metrics=foreach($file in 'awqbench.log','bench64.log'){
 $test=if($file -eq 'bench64.log'){'holdout'}else{'.'}
 $sw=Import-Csv "$test/awq_fixed.csv"
 $gen=(Select-String '^GEN ' $file).Line
 if($gen.Count -ne $sw.Count){throw 'missing results'}
 foreach($line in $gen){
  $tag,$id,$pred,$cycles,$layers,$head,$mat,$load,$logit,$hash,$step=$line.Split(' ')
  $row=$sw|Where-Object id -eq $id
  if($pred -ne $row.pred){throw "wrong token $id"}
  [pscustomobject]@{set=$test;id=$id;bf16=$row.bf16;fpga=$pred;hit=[int]($pred -eq $row.bf16);cycles=[int]$cycles;ms=[int]$cycles/100000;matrix_ms=[int]$mat/100000;layers_ms=[int]$layers/100000;head_ms=([int]$cycles-[int]$head)/100000;logit=$logit;hash=$hash}
 }
}
$metrics|Export-Csv board_awq.csv -NoTypeInformation
foreach($key in 'ms','layers_ms','matrix_ms','head_ms'){$metrics|Measure-Object $key -Average -Minimum -Maximum|Format-Table Property,Average,Minimum,Maximum}
1000/($metrics|Measure-Object ms -Average).Average
