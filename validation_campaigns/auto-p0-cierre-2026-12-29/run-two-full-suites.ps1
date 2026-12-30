$ErrorActionPreference = 'Continue'
Set-Location 'C:\Users\josea\Documents\Informatica\Typescript\Bolsa_V1'
$campaign = 'validation_campaigns\auto-p0-cierre-2026-12-29'
$out = Join-Path $campaign 'logs'
New-Item -ItemType Directory -Force -Path $out | Out-Null

# Entorno limpio: DATABASE_URL proviene de .env vía scripts/lib/load-env.mjs
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
Remove-Item Env:BOLSA_TEST_DB_ISOLATED -ErrorAction SilentlyContinue
Remove-Item Env:CI -ErrorAction SilentlyContinue

$identity = [ordered]@{
  head = (git rev-parse HEAD).Trim()
  branch = (git rev-parse --abbrev-ref HEAD).Trim()
  statusEntries = @(git status --porcelain=v1 -uall).Count
  dirtyDiffHash = ((git diff HEAD --binary | git hash-object --stdin)).Trim()
  capturedAtUtc = (Get-Date).ToUniversalTime().ToString('o')
}
$identity | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 (Join-Path $campaign 'artifacts\identity-before.json')

$meta = @()
foreach ($n in 1, 2) {
  $start = (Get-Date).ToUniversalTime().ToString('o')
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  $proc = Start-Process -FilePath 'pnpm.cmd' -ArgumentList 'test:py' -WorkingDirectory (Get-Location).Path `
    -RedirectStandardOutput (Join-Path $out "test-py-run$n.out.log") `
    -RedirectStandardError (Join-Path $out "test-py-run$n.err.log") `
    -PassThru -WindowStyle Hidden -Wait
  $sw.Stop()
  $end = (Get-Date).ToUniversalTime().ToString('o')
  $meta += [pscustomobject]@{
    run = $n
    command = 'pnpm test:py'
    startedAtUtc = $start
    endedAtUtc = $end
    durationSeconds = [math]::Round($sw.Elapsed.TotalSeconds, 2)
    exitCode = $proc.ExitCode
    stdoutLog = "logs/test-py-run$n.out.log"
    stderrLog = "logs/test-py-run$n.err.log"
  }
  $meta | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 (Join-Path $campaign 'logs\test-py-runs-meta.json')
}

$identityAfter = [ordered]@{
  head = (git rev-parse HEAD).Trim()
  branch = (git rev-parse --abbrev-ref HEAD).Trim()
  statusEntries = @(git status --porcelain=v1 -uall).Count
  dirtyDiffHash = ((git diff HEAD --binary | git hash-object --stdin)).Trim()
  capturedAtUtc = (Get-Date).ToUniversalTime().ToString('o')
}
$identityAfter | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 (Join-Path $campaign 'artifacts\identity-after.json')

# Copia del log de eventos del runner correspondiente a estas dos ejecuciones
Copy-Item 'logs\agent\events.log' (Join-Path $out 'agent-events-during-full-runs.log') -Force

# Comprobación posterior de bases residuales (solo lectura, sin credenciales en salida)
@'
import json, os, re, datetime
raw = open('.env', encoding='utf-8').read()
url = re.search(r'^DATABASE_URL=(.+)$', raw, re.M).group(1).strip()
base = url.split('?')[0]
admin = base.rsplit('/', 1)[0] + '/postgres'
import psycopg
with psycopg.connect(admin, connect_timeout=10) as conn:
    rows = conn.execute("SELECT datname FROM pg_database WHERE datname LIKE 'bolsa_v1_test%' ORDER BY 1").fetchall()
    names = [r[0] for r in rows]
print(json.dumps({
    'capturedAtUtc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'residualTestDatabases': names,
    'residualCount': len(names),
}, ensure_ascii=False, indent=2))
'@ | python - > (Join-Path $campaign 'artifacts\post-run-residual-databases.json')
