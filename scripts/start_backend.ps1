param(
    [switch]$DemoDb,
    [switch]$ResetDemo,
    [switch]$OfflineRuleEngine
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    throw "Python virtual environment not found at $PythonExe. Create it first with: python -m venv .venv"
}

if ($DemoDb -or $ResetDemo) {
    $DemoDbPath = "data/demo_atlas.db"
    $DemoFaissPath = "data/demo_atlas_faiss"
    if ($ResetDemo -or -not (Test-Path (Join-Path $RepoRoot $DemoDbPath))) {
        Write-Host "[MemoryMesh] Initializing Project Atlas demo database..."
        $initArgs = @("-m", "backend.scripts.init_atlas_demo")
        if ($ResetDemo) { $initArgs += "--reset" }
        if ($OfflineRuleEngine) { $initArgs += "--offline-rule-engine" }
        & $PythonExe @initArgs
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    $env:DATABASE_URL = "sqlite:///$DemoDbPath"
    $env:FAISS_INDEX_PATH = $DemoFaissPath
    Write-Host "[MemoryMesh] Active database: $DemoDbPath (isolated demo DB)"
} else {
    Write-Host "[MemoryMesh] Active database: configured DATABASE_URL from .env / environment"
}

if ($OfflineRuleEngine) {
    $env:MEMORYMESH_DISABLE_GEMINI = "1"
    Write-Host "[MemoryMesh] Mode: Offline Rule Engine (no live Gemini calls)"
}

Write-Host "[MemoryMesh] Starting Flask backend on http://127.0.0.1:5000 ..."
& $PythonExe -m backend.app
