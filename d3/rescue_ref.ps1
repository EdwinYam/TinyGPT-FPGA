param([string]$mode,[switch]$Test)
$ErrorActionPreference='Stop'
$dir=if($Test){'rescue'}else{"rescue/val_$mode"}
if(!$Test){New-Item -ItemType Directory -Force $dir|Out-Null}
$s=(Get-Content GoldenFast.cs -Raw).Replace('fast/',"$dir/")
if($mode -ne 'base'){$s=$s.Replace('fast8.bin',"D:/Qwen535/mlp/$mode.bin")}
$ids=[int[]]@()
if($Test){$ids=[int[]]((Import-Csv awq_g128.csv).id+(Import-Csv holdout/awq_g128.csv).id)}
else{$s=$s.Replace('self16/tokens.txt','rescue/val.ids').Replace('i<8;i++){id=Test','i<0;i++){id=Test')}
Add-Type -TypeDefinition $s -CompilerOptions '/optimize'
[GoldenFast]::Run("$PWD",$ids)
$a=Import-Csv "$dir/ref.csv"|Where-Object tag -like 's*'
"$mode $($a.Count) $([Math]::Exp(($a|Measure-Object nll -Average).Average))"
