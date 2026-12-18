$ErrorActionPreference='Stop'
Add-Type -Path "$PWD/GoldenFast.cs" -CompilerOptions '/optimize'
[GoldenFast]::Run("$PWD",[int[]]((Import-Csv awq_g128.csv).id+(Import-Csv holdout/awq_g128.csv).id))
