param(
    [ValidateSet('mac','core','ui','all')] [string]$Stage = 'all',
    [ValidateSet('starter','solution')] [string]$Edition = 'solution',
    [string]$ModelSim = 'C:/intelFPGA_lite/20.1/modelsim_ase/win32aloem'
)
$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '../tinygpt')).Path
$build = Join-Path $PSScriptRoot "build/$Stage-$Edition"
New-Item -ItemType Directory -Path $build -Force | Out-Null

function Invoke-Simulator([string]$program, [string[]]$arguments) {
    & (Join-Path $ModelSim "$program.exe") @arguments
    if ($LASTEXITCODE -ne 0) { throw "$program failed with exit code $LASTEXITCODE" }
}

function Test-Simulation([string]$top, [int]$expectedPasses) {
    $output = & (Join-Path $ModelSim 'vsim.exe') -c -onfinish exit $top -do 'run -all'
    $code = $LASTEXITCODE
    $output | Write-Output
    $passes = @($output | Select-String '^# PASS').Count
    $failure = $output | Select-String '\*\* (Fatal|Error):'
    if ($code -ne 0 -or $failure -or $passes -ne $expectedPasses) {
        throw "$top reported $passes/$expectedPasses passing cases (exit $code)"
    }
}

Push-Location $build
try {
    if (-not (Test-Path work)) { Invoke-Simulator vlib @('work') }
    if ($Stage -in 'mac','all') {
        $mac = Join-Path $PSScriptRoot "$Edition/course_mac.sv"
        $bench = Join-Path $PSScriptRoot 'course_mac_tb.sv'
        Invoke-Simulator vlog @('-sv', $mac, $bench)
        Test-Simulation work.course_mac_tb 1
    }
    if ($Stage -in 'core','ui','all') {
        New-Item -ItemType Directory -Path inference_rom -Force | Out-Null
        Copy-Item -Path "$project/inference_rom/*.hex" -Destination inference_rom
        $files = @('gemv_mac16','attention_divider','tinygpt_core','tinygpt_core_tb',
            'ascii_seg7','seg7','story_marquee','tinygpt_de1','tinygpt_de1_tb')
        $sources = @('-sv') + @($files | ForEach-Object { "$project/rtl/$_.sv" })
        Invoke-Simulator vlog $sources
        if ($Stage -in 'core','all') {
            Test-Simulation work.tinygpt_core_tb 32
        }
        if ($Stage -in 'ui','all') {
            Test-Simulation work.tinygpt_de1_tb 3
        }
    }
}
finally { Pop-Location }
