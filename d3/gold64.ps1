$ErrorActionPreference='Stop'
$ids=[int[]](Import-Csv holdout/awq_g128.csv).id
if($ids.Count -ne 64 -or (Get-FileHash awq_g128.scales).Hash -ne (Get-FileHash holdout/awq_g128.scales).Hash){throw 'check scales'}
Add-Type -Path "$PWD/GoldenAwq.cs" -CompilerOptions '/optimize'
[GoldenAwq]::Run("$PWD",$ids)
