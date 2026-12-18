$ErrorActionPreference='Stop'
Add-Type -TypeDefinition ((Get-Content Sweep.cs -Raw)+(Get-Content PackSeq.cs -Raw)) -CompilerOptions '/optimize'
[Sweep]::Pack("$PWD")

