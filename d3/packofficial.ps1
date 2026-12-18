$ErrorActionPreference='Stop'
Add-Type -TypeDefinition ((Get-Content Official.cs -Raw)+(Get-Content PackOfficial.cs -Raw)) -CompilerOptions '/optimize'
[Official]::Pack("$PWD")
