param(
    [string]$DbPath = "data/demo_atlas.db",
    [string]$BackendUrl = "http://127.0.0.1:5000"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$ResolvedDb = Join-Path $RepoRoot $DbPath

Write-Host "[1/3] Checking Flask backend health ($BackendUrl/api/health)..."
$health = Invoke-RestMethod -Uri "$BackendUrl/api/health" -Method Get -TimeoutSec 5
Write-Host ("  status={0} service={1} llm_enabled={2} model={3} db_type={4}" -f `
    $health.status, $health.service, $health.llm_enabled, $health.gemini_model, $health.database)

Write-Host "[2/3] Checking live analytics & entity endpoints..."
$analytics = Invoke-RestMethod -Uri "$BackendUrl/api/analytics" -Method Get -TimeoutSec 5
$entities = Invoke-RestMethod -Uri "$BackendUrl/api/entities" -Method Get -TimeoutSec 5
$entityNames = ($entities.entities | ForEach-Object { $_.canonical_name }) -join ", "
Write-Host ("  total_memories={0} active={1} historical={2} unresolved_conflicts={3}" -f `
    $analytics.total_memories, $analytics.active_memories, $analytics.historical_memories, $analytics.unresolved_conflicts)
Write-Host "  entities: $entityNames"

Write-Host "[3/3] Checking SQLite connectivity for $DbPath..."
if (Test-Path $ResolvedDb) {
    & $PythonExe -c "import sqlite3, sys; c=sqlite3.connect(sys.argv[1]); print('  sqlite_ok memories=' + str(c.execute('SELECT COUNT(*) FROM memories').fetchone()[0]) + ' entities=' + str(c.execute('SELECT COUNT(*) FROM entities').fetchone()[0])); c.close()" $ResolvedDb
} else {
    Write-Host "  file not found yet at $ResolvedDb (create with: .\.venv\Scripts\python.exe -m backend.scripts.init_atlas_demo --reset)"
}
