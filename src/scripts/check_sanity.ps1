$ErrorActionPreference = "Stop"

$rootDir = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $rootDir

$pythonBin = $env:PYTHON_BIN
if ([string]::IsNullOrWhiteSpace($pythonBin)) {
    $pythonBin = "python"
}

Write-Host "[sanity] compileall src/robot_grasp run/testing_ui run/model_validation"
& $pythonBin -m compileall src/robot_grasp run/testing_ui run/model_validation
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "[sanity] py_compile key entrypoints"
& $pythonBin -m py_compile run/testing_ui/run_ui.py run/model_validation/train_a2_surrogate.py
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "[sanity] running test suite"
& $pythonBin -m pytest src/tests -q --tb=short
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "[sanity] OK"

