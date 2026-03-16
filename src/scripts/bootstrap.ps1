param(
    [string]$PythonBin = "python"
)

$ErrorActionPreference = "Stop"

$rootDir = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $rootDir

$venvPython = ".\.venv\Scripts\python.exe"

if (-not (Test-Path $venvPython)) {
    Write-Host "[bootstrap] creating virtual environment (.venv)"
    & $PythonBin -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}

Write-Host "[bootstrap] upgrading pip/setuptools/wheel"
& $venvPython -m pip install --upgrade pip setuptools wheel
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "[bootstrap] installing project requirements"
& $venvPython -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "[bootstrap] done"
Write-Host "[bootstrap] activate with: .\.venv\Scripts\Activate.ps1"
