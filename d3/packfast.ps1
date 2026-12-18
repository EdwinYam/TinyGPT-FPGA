$ErrorActionPreference='Stop'
Add-Type -TypeDefinition ((Get-Content Sweep.cs -Raw)+(Get-Content PackFast.cs -Raw)) -CompilerOptions '/optimize'
[Sweep]::Pack("$PWD")

