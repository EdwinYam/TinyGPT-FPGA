$ErrorActionPreference='Stop'
Add-Type -Path "$PWD/Sweep.cs" -CompilerOptions '/optimize'
[Sweep]::Run("$PWD")
