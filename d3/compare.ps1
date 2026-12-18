param([string]$Name)
$ErrorActionPreference='Stop'
Add-Type -Path "$PWD/Official.cs" -CompilerOptions '/optimize'
[Official]::Run("$PWD",$Name)
Get-Content "official/$Name.csv"
