$ErrorActionPreference = "Stop"

$rootDir = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $rootDir

$venvPython = Join-Path $rootDir ".venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    $pythonBin = $venvPython
}
else {
    $pythonBin = $env:PYTHON_BIN
    if ([string]::IsNullOrWhiteSpace($pythonBin)) {
        $pythonBin = "python"
    }
}

Write-Host "[obsidian-map] regenerating architecture artifacts + Obsidian notes"
& $pythonBin run/architecture/codebase_analysis/export_obsidian_module_map.py --run-analysis --clean @args
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "[obsidian-map] done"
