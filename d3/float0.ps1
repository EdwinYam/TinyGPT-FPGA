param([string]$Prefix='real')
Set-Location $PSScriptRoot
Add-Type -Path "$PWD/Float0.cs"
[Float0]::Run("$PWD",$Prefix)
