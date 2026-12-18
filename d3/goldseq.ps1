$ErrorActionPreference='Stop'
Add-Type -Path "$PWD/GoldenSeq.cs" -CompilerOptions '/optimize'
[GoldenSeq]::Run("$PWD",[int[]]((Import-Csv awq_g128.csv).id+(Import-Csv holdout/awq_g128.csv).id))
