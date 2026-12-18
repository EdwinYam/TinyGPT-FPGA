$ErrorActionPreference='Stop'
Add-Type -TypeDefinition ((Get-Content Sweep.cs -Raw)+(Get-Content Pack.cs -Raw)) -CompilerOptions '/optimize'
[Sweep]::Pack("$PWD")
