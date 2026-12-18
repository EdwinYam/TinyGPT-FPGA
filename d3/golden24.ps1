param([int[]]$Ids=@(9707,785,13048,3838,12522))
Set-Location $PSScriptRoot
Add-Type -Path "$PWD/Golden24.cs"
[Golden24]::Run("$PWD",$Ids)
