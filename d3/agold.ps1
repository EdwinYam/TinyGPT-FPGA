$ErrorActionPreference='Stop'
Add-Type -Path "$PWD/GoldenAwq.cs" -CompilerOptions '/optimize'
[GoldenAwq]::Run("$PWD",[int[]](Import-Csv awq_g128.csv).id)
