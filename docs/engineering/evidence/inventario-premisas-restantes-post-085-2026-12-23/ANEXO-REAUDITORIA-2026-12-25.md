# Anexo de reauditoría — 2026-12-25

Anexo posterior al [README histórico](./README.md), que se conserva byte a byte
intacto (incluida su huella en los manifiestos de ciclos posteriores). No
reescribe el cuerpo original; declara qué afirmaciones quedan superadas por el
código y las pruebas del sello `v2.88.254-beta` (`6da6897e`).

Expediente canónico de la reauditoría:
[`reauditoria-premisas-2026-12-25`](../reauditoria-premisas-2026-12-25/README.md).

## Afirmaciones superadas

1. **§1 «Queda de medición» — camino `1h` con umbral primero y ausencia de test.**
   Superada. [`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)
   implementa `threshold_first`: cuenta como cierre adverso aunque el cierre
   diario recupere, dos eventos adversos consecutivos invalidan y uno aislado
   termina como `threshold_pierced`. Pruebas:
   [`test_analysis_card_v1.py`](../../../../packages/py/analytics/tests/test_analysis_card_v1.py)
   (`test_threshold_first_then_adverse_close_invalidates`,
   `test_threshold_first_single_adverse_bar_closes_pierced_not_held`,
   `test_two_consecutive_threshold_first_bars_invalidate_without_t2_touch`).
2. **§1 «Calendario laborable sin festivos BME».**
   Superada. [`sessions_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/sessions_v1.py)
   resuelve ventanas diarias con sesiones del manifiesto (incluye festivos BME)
   y semanas ISO para `1wk`, con fallback declarado. Pruebas:
   `test_weekly_window_closes_with_20_closed_bars_not_daily_sessions`,
   `test_weekly_missing_entire_week_keeps_session_gap`,
   `test_daily_window_uses_manifest_sessions_and_ignores_holiday_gap`; sondas
   `scripts/verify/verify_technical_analysis_measurement.py` (5/5 `ok: true`).
3. **§3 «El ACK no tiene `profileVersion` inmutable; rollback de un solo nivel
   `previous`».**
   Superada en código. La migración
   [`086_analysis_profile_versions.py`](../../../../packages/py/infrastructure/alembic/versions/086_analysis_profile_versions.py)
   crea `analysis_engine_profile_versions` con `parent_version_id`,
   `parameter_hash` y `source_proposal_id`; el servicio
   [`technical_analysis_service.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)
   versiona en ACK, permite rollback a cualquier versión anterior y veta sin
   borrar historial. Pruebas:
   [`test_technical_analysis_profile_versions.py`](../../../../packages/py/application/tests/test_technical_analysis_profile_versions.py).
4. **Scorecard y `-1R` adverso.** El scorecard versionado segmenta por motor,
   perfil (`profileVersion`), activo, timeframe y periodo, y separa el supuesto
   adverso `-1R` de `INCONCLUSIVE` en `inconclusiveAdverse`
   ([`scorecard_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/scorecard_v1.py),
   [`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)).
5. **Contrato de noticias.** El canal valida `NewsChannelV1`, congela la lectura
   al as-of y usa LLM local o heurística declarada
   ([`technical_analysis_news.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_news.py)).

## Lo que sigue vigente

- ADR-059.2 sin abrir; autoaprendizaje completo no implementado; selección y
  optimización de indicadores no implementadas.
- Backlog del pack v2 abierto (RSI en serie plana, confirmación de ZigZag,
  trazabilidad temporal de pivots).
- ADR-058 no se reabre; `activationAllowed=false`; AUTO/PAPER/LIVE apagados.

## Límite

La sonda de solo lectura enlazada en el expediente canónico consultó la base
viva el 2026-12-25 (revisión `086_analysis_profile_versions`, 10 filas de
ledger, 6 `in_progress`, `closedOperable=0`) sin cambiar el dictamen
histórico. Este anexo solo actualiza el estado de las afirmaciones
documentales frente al código sellado por `v2.88.254-beta`.
