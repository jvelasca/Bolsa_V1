$ErrorActionPreference = 'Continue'
Set-Location 'C:\Users\josea\Documents\Informatica\Typescript\Bolsa_V1'
$root = (Get-Location).Path
$campaign = 'validation_campaigns\auto-rebaseline-2026-12-29'
$logs = Join-Path $campaign 'logs'
$artifacts = Join-Path $campaign 'artifacts'
New-Item -ItemType Directory -Force -Path $logs, $artifacts | Out-Null
$startedAtUtc = (Get-Date).ToUniversalTime().ToString('o')

$webOut = Join-Path $logs 'web-data-quality.out.log'
$webErr = Join-Path $logs 'web-data-quality.err.log'
$webJson = Join-Path $root (Join-Path $artifacts 'web-data-quality-vitest.json')
if (Test-Path $webJson) { Remove-Item $webJson -Force }
$webTargets = @(
  'src/features/auto/data-quality-contract.test.ts',
  'src/features/auto/data-quality-pipeline.integration.test.tsx',
  'src/features/auto/auto-no-trade-panel.test.tsx',
  'src/features/trading/decision-explain-panel.test.tsx',
  'src/features/trading/operativa-cockpit-card.test.tsx'
)
$webArgs = @('--filter', '@bolsa/web', 'exec', 'vitest', 'run') + $webTargets + @('--reporter=json', "--outputFile=$webJson")
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$pWeb = Start-Process -FilePath 'pnpm.cmd' -ArgumentList $webArgs -WorkingDirectory $root -RedirectStandardOutput $webOut -RedirectStandardError $webErr -PassThru -WindowStyle Hidden -Wait
$sw.Stop()
$webExit = $pWeb.ExitCode
$webDuration = [math]::Round($sw.Elapsed.TotalSeconds, 2)

$sharedOut = Join-Path $logs 'shared-data-quality.out.log'
$sharedErr = Join-Path $logs 'shared-data-quality.err.log'
$sharedJson = Join-Path $root (Join-Path $artifacts 'shared-decision-explain-view-vitest.json')
if (Test-Path $sharedJson) { Remove-Item $sharedJson -Force }
$sharedTargets = @('src/cognitive/decision-explain-view.test.ts')
$sharedArgs = @('--filter', '@bolsa/shared', 'exec', 'vitest', 'run') + $sharedTargets + @('--reporter=json', "--outputFile=$sharedJson")
$sw2 = [System.Diagnostics.Stopwatch]::StartNew()
$pShared = Start-Process -FilePath 'pnpm.cmd' -ArgumentList $sharedArgs -WorkingDirectory $root -RedirectStandardOutput $sharedOut -RedirectStandardError $sharedErr -PassThru -WindowStyle Hidden -Wait
$sw2.Stop()
$sharedExit = $pShared.ExitCode
$sharedDuration = [math]::Round($sw2.Elapsed.TotalSeconds, 2)

$meta = [ordered]@{
  campaignId = 'auto-rebaseline-2026-12-29'
  startedAtUtc = $startedAtUtc
  web = [ordered]@{
    command = "pnpm --filter @bolsa/web exec vitest run $($webTargets -join ' ') --reporter=json --outputFile=$webJson"
    exitCode = $webExit
    durationSeconds = $webDuration
    stdoutLog = 'logs/web-data-quality.out.log'
    stderrLog = 'logs/web-data-quality.err.log'
    json = 'artifacts/web-data-quality-vitest.json'
  }
  shared = [ordered]@{
    command = "pnpm --filter @bolsa/shared exec vitest run $($sharedTargets -join ' ') --reporter=json --outputFile=$sharedJson"
    exitCode = $sharedExit
    durationSeconds = $sharedDuration
    stdoutLog = 'logs/shared-data-quality.out.log'
    stderrLog = 'logs/shared-data-quality.err.log'
    json = 'artifacts/shared-decision-explain-view-vitest.json'
  }
  endedAtUtc = (Get-Date).ToUniversalTime().ToString('o')
}
$meta | ConvertTo-Json -Depth 6 | Set-Content -Encoding UTF8 (Join-Path $artifacts 'web-data-quality-meta.json')
Write-Output (ConvertTo-Json $meta -Depth 6)
exit $(if ($webExit -eq 0 -and $sharedExit -eq 0) { 0 } else { 1 })
