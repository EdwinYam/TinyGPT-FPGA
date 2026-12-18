Set-Location $PSScriptRoot
Add-Type -Path "$PWD/Reference0.cs"
[Reference0]::Run("$PWD")
