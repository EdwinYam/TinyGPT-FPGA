param([int[]]$Ids=@(9707,785,13048,3838,12522))
Set-Location $PSScriptRoot
Add-Type -Path "$PWD/FP24.cs"
[FP24]::Run("$PWD",$Ids)
