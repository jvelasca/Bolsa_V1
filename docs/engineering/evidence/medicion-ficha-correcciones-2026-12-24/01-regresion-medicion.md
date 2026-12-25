# Regresión de medición — 2026-12-24

Cierre de fases 1–3 del plan incremental: calendario por venue/timeframe y
`threshold_first` con barras 1h. Sin cambios en goldens del pack, umbrales
60/40, T1/T2, indicadores ni modos AUTO/PAPER/LIVE.

## Identidad

- HEAD: `c85ff9a13b570d5500d2d59abe22d01a142d47f4` (árbol de trabajo sucio,
  sin commit nuevo por no haberse solicitado).
- Hashes de ficheros modificados: ver `01-regresion-hashes.sha256.txt`.
- Línea base previa a cambios: `00-baseline.md`, `00-baseline-probes.txt`.

## Defectos cubiertos (fallaban antes, pasan después)

| Sonda | Antes (`00-baseline-probes.txt`) | Después |
| --- | --- | --- |
| 20 barras semanales | `in_progress session_gap 20` | `threshold_held` (`calendarSource=weekday_fallback` si no hay manifiesto; `manifest` con BME) |
| 20 cierres diarios con festivo | `in_progress session_gap 20` | `threshold_held` sin hueco con sesiones del manifiesto |
| `threshold_first` + cierre diario adverso | `in_progress 2` | `invalidated 2` |

## Comandos ejecutados

```powershell
.\.venv\Scripts\python.exe -m pytest `
  packages\py\analytics\tests\test_analysis_card_v1.py `
  packages\py\analytics\tests\test_analysis_pack_v2_golden.py `
  packages\py\analytics\tests\test_analysis_learning_feed_v1.py `
  packages\py\application\tests\test_technical_analysis_learning_feed.py `
  packages\py\application\tests\test_technical_analysis_closed_bars.py `
  packages\py\application\tests\test_technical_analysis_news.py `
  packages\py\application\tests\test_technical_analysis_measurement.py -q
```

Resultado: **88 passed in 4.30s** (salida en `01-pytest-regresion.txt`).

```powershell
.\.venv\Scripts\python.exe -B scripts\verify\verify_technical_analysis_measurement.py
```

Resultado: 5 sondas `ok: true` (diario con festivo del manifiesto, semanal 20
barras, semana ISO ausente, `threshold_first` + adverso y `threshold_first`
aislado → `threshold_pierced`).

```powershell
.\.venv\Scripts\ruff.exe check <ficheros tocados>
.\.venv\Scripts\mypy.exe packages\py\analytics\src\bolsa_analytics\analysis\outcome_v1.py `
  packages\py\analytics\src\bolsa_analytics\analysis\sessions_v1.py `
  packages\py\application\src\bolsa_application\technical_analysis_service.py
```

Resultado: ruff `All checks passed!`; mypy `Success: no issues found in 3 source files`.

## Cobertura nueva

- `packages/py/analytics/src/bolsa_analytics/analysis/sessions_v1.py`: helper
  puro de sesiones (`1d` por manifiesto, `1wk` por semanas ISO, fallback
  declarado).
- `outcome_v1.py`: bloque `calendarVenue` / `calendarSource` / `calendarGap` /
  `calendarFallbackReason`; `threshold_first` cuenta como cierre adverso,
  marca `pierced`, encadena racha, invalida a los 2 y no acredita T2 en esa vela.
- `technical_analysis_service.py`: resuelve manifiesto del venue vía
  `canonical_calendar_venue` + resolver inyectado por la API; fallback declarado
  si falta manifiesto/cobertura.
- Tests: `test_analysis_card_v1.py` y `test_technical_analysis_measurement.py`.
