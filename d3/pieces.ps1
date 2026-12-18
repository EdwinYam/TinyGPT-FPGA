param([int[]]$Ids=@(9707,785,13048,3838,12522))
Set-Location $PSScriptRoot
$tok=Get-Content tokenizer.json -Raw|ConvertFrom-Json -AsHashtable
$byId=@{}
foreach($pair in $tok.model.vocab.GetEnumerator()){$byId[[int]$pair.Value]=$pair.Key}
foreach($e in $tok.added_tokens){$byId[[int]$e.id]=$e.content}
$decode=@{}
$extended=256
foreach($i in 0..255){
 if(($i -ge 33 -and $i -le 126) -or ($i -ge 161 -and $i -le 172) -or $i -ge 174){$decode[[char]$i]=$i}
 else{$decode[[char]$extended]=$i;$extended++}
}
function ShowPiece([int]$n){
 if(!$byId.ContainsKey($n)){return "<unused $n>"}
 $bytes=[byte[]]($byId[$n].ToCharArray() | ForEach-Object {$decode[$_]})
 return ([Text.Encoding]::UTF8.GetString($bytes) | ConvertTo-Json -Compress)
}
foreach($i in $Ids){"$i $(ShowPiece $i)"}
