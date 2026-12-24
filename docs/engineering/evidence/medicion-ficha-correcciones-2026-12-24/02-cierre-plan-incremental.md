# Cierre del plan incremental de medición ficha ADR-058/059 — 2026-12-24

Dictamen de cierre de solo lectura de las fases 1-11 del plan incremental.
Se preservan intactos los expedientes previos y no se creó commit ni se hizo
push (no solicitado; árbol de trabajo con cambios de ciclos anteriores).

## Identidad

- HEAD: `c85ff9a13b570d5500d2d59abe22d01a142d47f4`
- Estado: árbol de trabajo modificado; `git status --short` = 135 entradas
  (incluye cambios previos no atribuibles a este plan).
- `git diff --check`: limpio (solo avisos CRLF/LF de ficheros previos).
- SHA-256 de los ficheros centrales del plan:
  [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt).
- Línea base y regresión previas: `00-baseline.md`, `00-baseline-probes.txt`,
  `01-regresion-medicion.md`.

## Fases cubiertas

1. **Calendario y ventana** — `sessions_v1.py` (sesiones de manifiesto para
   `1d`, semanas ISO para `1wk`, fallback declarado) y `outcome_v1.py`
   (`calendarVenue`, `calendarSource`, `calendarGap`, `calendarFallbackReason`);
   `threshold_first` cuenta como cierre adverso en `1h`, marca
   `threshold_pierced`, encadena racha e invalida a los 2 cierres adversos.
2. **Threshold first con 1h** — contrato fijado en
   `test_analysis_card_v1.py` y `test_technical_analysis_measurement.py`.
3. **Regresión de medición** — sondas reproducibles y expediente
   `01-regresion-medicion.md`.
4. **Scorecard versionado** — `scorecard_v1.py` por motor, perfil, activo,
   timeframe y periodo; `-1R` adverso de fichas inconclusas informado aparte.
5. **Versionado inmutable de perfil** — migración
   `086_analysis_profile_versions` (no aplicada sobre `bolsa_v1`), repositorio
   con ACK crea versión hija con hash y rollback multinivel sin borrar
   historial; las propuestas rechazadas no tocan el perfil.
6. **Integración diagnóstico-simulador** — `simulation_input_v1.py` adapta el
   ledger cerrado de solo lectura con episodios no solapados;
   `improvement_v1.py` y `evaluate_improvement_candidate` alinean el replay al
   offset de 60 barras cerradas, pasan `as_of_bar_date`, `timeframe`,
   sesiones/calendario e `intrabar_bars`; `integrationsAutomatically=false`.
7. **Noticias: gobernanza y contrato** — `technical_analysis_news.py` usa
   `get_default_proxy()` o proxy inyectado, valida `NewsChannelV1`
   (`stance` estricto y `summary` no vacío con longitud limitada); payload
   inválido queda `inconclusive` con hueco declarado; proveedor ausente usa
   fallback heurístico declarado; no altera porcentajes técnicos ni publicación
   congelada.
8. **Backlog versionado del pack** — `docs/engineering/backlog-versionado-pack-adr058-2026-12-24.md`
   recoge BK-PACK-01 (RSI en serie plana), BK-PACK-02 (fecha de confirmación
   ZigZag) y BK-PACK-03 (OHLC/sesión/`availableAt` de pivots). No ejecutado;
   `analysis_pack_v2` y sus goldens intactos.
9. **Puerta ADR-059.2** — `docs/engineering/puerta-adr059-2-aprendizaje-2026-12-24.md`:
   puerta **CERRADA**. Requiere muestra cerrada suficiente
   (`closedOperable >= 20`, al menos 2 valores), diagnóstico reproducible y
   autorización expresa del usuario. No se inició optimización ni hipótesis.

## Batería de cierre ejecutada

Detalle en [`02-cierre-pytest.txt`](./02-cierre-pytest.txt):

- Pytest focalizado de ficha, goldens, learning feed, improvement, scorecard
  y aplicación (fases 1-7 + noticias): **115 passed in 7.55s**.
- Batería completa de `packages/py/application/tests`: **4071 passed,
  5 skipped in 250.30s** (exit_code 0).
- Sondas `scripts/verify/verify_technical_analysis_measurement.py`: **5/5
  `ok: true`** (festivo de manifiesto, 20 barras semanales, semana ISO
  ausente, `threshold_first` + adverso, `threshold_first` aislado
  `threshold_pierced`).
- Web: `pnpm --filter @bolsa/web typecheck` exit 0; lint exit 0;
  `vitest run src/features/trading/operativa-analisis-diario.test.tsx`
  1 archivo / **4 passed**.

## Límites y salvaguardas

- No se aplicaron migraciones sobre `bolsa_v1`; no se arrancó API, workers,
  launcher ni servicios vivos durante este cierre.
- No se modificaron umbrales 60/40, T1/T2, indicadores del pack v2, goldens v2
  ni modos AUTO/PAPER/LIVE.
- Sin commit de cierre por no existir solicitud de commit/push; la identidad
  queda fijada por HEAD más los SHA-256 del expediente.
- Criterio de aceptación del plan: ambos defectos de medición cerrados con
  tests de regresión y sondas `ok: true`; medición reproducible en árbol de
  trabajo con las huellas registradas; pack, umbrales y AUTO/PAPER sin cambios.
