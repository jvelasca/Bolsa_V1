$ErrorActionPreference = 'Continue'
Set-Location 'C:\Users\josea\Documents\Informatica\Typescript\Bolsa_V1'
$campaign = 'validation_campaigns\auto-rebaseline-2026-12-29'
$logs = Join-Path $campaign 'logs'
$artifacts = Join-Path $campaign 'artifacts'
New-Item -ItemType Directory -Force -Path $logs, $artifacts | Out-Null

Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
Remove-Item Env:BOLSA_TEST_DB_ISOLATED -ErrorAction SilentlyContinue
Remove-Item Env:CI -ErrorAction SilentlyContinue
Remove-Item Env:AUTO_AUDIT_PG_DATABASE_URL -ErrorAction SilentlyContinue
Remove-Item Env:AUTO_AUDIT_PG_REQUIRED -ErrorAction SilentlyContinue

$targets = @(
  'apps/api-python/tests/test_auto_wave1_audit_clis.py',
  'apps/api-python/tests/test_auto_identity_audit_db_snapshot.py',
  'apps/api-python/tests/test_auto_identity_chain_battery_pg.py',
  'apps/api-python/tests/test_auto_identity_chain_pnl_residual_pg.py',
  'apps/api-python/tests/test_auto_v44_exit_identity_pg.py',
  'packages/py/analytics/tests/test_data_quality_contract.py',
  'packages/py/analytics/tests/test_data_quality_contract_vectors.py',
  'packages/py/analytics/tests/test_data_freshness.py',
  'packages/py/analytics/tests/test_feature_registry_golden.py',
  'packages/py/analytics/tests/test_indicators.py',
  'packages/py/analytics/tests/test_indicator_compute.py',
  'packages/py/analytics/tests/test_indicators_s9_validation.py',
  'packages/py/analytics/tests/test_no_lookahead.py',
  'packages/py/market/tests/test_market_calendar.py',
  'packages/py/market/tests/test_market_calendar_manifest.py',
  'packages/py/market/tests/test_market_calendar_venues.py',
  'packages/py/infrastructure/tests/test_market_calendar_catalog.py',
  'packages/py/application/tests/test_dia_d_sim_calendar_manifest.py',
  'packages/py/application/tests/test_f1_risk_and_router_data_quality.py',
  'packages/py/application/tests/test_daily_opinion_service_hints.py',
  'packages/py/application/tests/test_liquidity_pit.py',
  'packages/py/application/tests/test_dia_d_sim_runs.py',
  'packages/py/application/tests/test_opening_permission.py',
  'apps/api-python/tests/test_auto_v2_closed_bars_and_bar_idempotency.py',
  'apps/api-python/tests/test_instrument_daily_opinion_quality_dto.py',
  'apps/api-python/tests/test_instrument_daily_opinions_query_reads.py',
  'apps/api-python/tests/test_pg_isolation_guard.py'
)
$env:AUTO_IDENTITY_CHAIN_PG_REQUIRED = '1'
$env:AUTO_RESERVATION_PG_REQUIRED = '1'

$junit = Join-Path $artifacts 'ola1-focused-junit.xml'
if (Test-Path $junit) { Remove-Item $junit -Force }
$meta = [ordered]@{
  campaignId = 'auto-rebaseline-2026-12-29'
  startedAtUtc = (Get-Date).ToUniversalTime().ToString('o')
  command = 'node scripts/run-python-tests-isolated.mjs <ola1-targets> --junitxml=validation_campaigns/auto-rebaseline-2026-12-29/artifacts/ola1-focused-junit.xml'
  targets = $targets
  suite = $null
}
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$proc = Start-Process -FilePath 'node.exe' -ArgumentList (@('scripts/run-python-tests-isolated.mjs') + $targets + @("--junitxml=$junit")) `
  -WorkingDirectory (Get-Location).Path `
  -RedirectStandardOutput (Join-Path $logs 'ola1-focused.out.log') `
  -RedirectStandardError (Join-Path $logs 'ola1-focused.err.log') `
  -PassThru -WindowStyle Hidden -Wait
$sw.Stop()
$meta.suite = [ordered]@{
  exitCode = $proc.ExitCode
  durationSeconds = [math]::Round($sw.Elapsed.TotalSeconds, 2)
  stdoutLog = 'logs/ola1-focused.out.log'
  stderrLog = 'logs/ola1-focused.err.log'
  junitXml = 'artifacts/ola1-focused-junit.xml'
}

# Auditorías CLI limpias (fixtures herméticos) y rechazo adversarial de escritura/migración.
$cliNames = @(
  'auto_data_integrity_audit.py',
  'auto_identity_audit.py',
  'auto_lookahead_audit.py',
  'auto_indicator_audit.py'
)
$cliMeta = @()
foreach ($name in $cliNames) {
  $slug = $name -replace '\.py$', ''
  $cleanOut = Join-Path $artifacts "cli_$slug.json"
  $cleanErr = Join-Path $logs "cli_$slug.err.log"
  $p1 = Start-Process -FilePath 'python.exe' -ArgumentList @("apps/api-python/scripts/$name") -WorkingDirectory (Get-Location).Path -RedirectStandardOutput $cleanOut -RedirectStandardError $cleanErr -PassThru -WindowStyle Hidden -Wait
  $advOut = Join-Path $artifacts "adversarial_cli_${slug}_write.json"
  $advErr = Join-Path $logs "adversarial_cli_${slug}_write.err.log"
  $p2 = Start-Process -FilePath 'python.exe' -ArgumentList @("apps/api-python/scripts/$name", '--write') -WorkingDirectory (Get-Location).Path -RedirectStandardOutput $advOut -RedirectStandardError $advErr -PassThru -WindowStyle Hidden -Wait
  $cliMeta += [ordered]@{
    script = "apps/api-python/scripts/$name"
    cleanFixture = [ordered]@{ command = "python apps/api-python/scripts/$name"; exitCode = $p1.ExitCode; stdout = "artifacts/cli_$slug.json" }
    adversarialWrite = [ordered]@{ command = "python apps/api-python/scripts/$name --write"; expectedExitCode = 2; exitCode = $p2.ExitCode; stdout = "artifacts/adversarial_cli_${slug}_write.json" }
  }
}
$meta.clis = $cliMeta

# Verificación de manifiestos de calendario A-07 (solo lectura).
if (Test-Path 'scripts\generate_market_calendar_manifests.py') {
  $calOut = Join-Path $logs 'market-calendar-manifests-check.out.log'
  $calErr = Join-Path $logs 'market-calendar-manifests-check.err.log'
  $p3 = Start-Process -FilePath 'python.exe' -ArgumentList @('scripts/generate_market_calendar_manifests.py', '--check') -WorkingDirectory (Get-Location).Path -RedirectStandardOutput $calOut -RedirectStandardError $calErr -PassThru -WindowStyle Hidden -Wait
  $meta.calendarManifestCheck = [ordered]@{ command = 'python scripts/generate_market_calendar_manifests.py --check'; exitCode = $p3.ExitCode; stdout = 'logs/market-calendar-manifests-check.out.log'; stderr = 'logs/market-calendar-manifests-check.err.log' }
}

$meta.endedAtUtc = (Get-Date).ToUniversalTime().ToString('o')
$meta | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 (Join-Path $artifacts 'ola1-focused-meta.json')
