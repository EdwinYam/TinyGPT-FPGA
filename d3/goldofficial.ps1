$ErrorActionPreference='Stop'
Add-Type -Path "$PWD/GoldenOfficial.cs" -CompilerOptions '/optimize'
[GoldenOfficial]::Run("$PWD",[int[]]((Import-Csv awq_g128.csv).id+(Import-Csv holdout/awq_g128.csv).id))
