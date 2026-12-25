# Anexo de reauditoría — 2026-12-25

Anexo posterior al [README histórico](./README.md), conservado byte a byte
intacto. No reescribe el registro; declara qué afirmaciones quedan superadas
por el código y las pruebas de `v2.88.254-beta` (`6da6897e`).

Expediente canónico:
[`reauditoria-premisas-2026-12-25`](../reauditoria-premisas-2026-12-25/README.md).

## Afirmaciones superadas

1. **§1 — `threshold_first` sin test y camino `1h` no implementado.**
   Superada. [`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)
   cuenta `threshold_first` como cierre adverso, invalida con dos consecutivos y
   cierra el aislado como `threshold_pierced`. Pruebas en
   [`test_analysis_card_v1.py`](../../../../packages/py/analytics/tests/test_analysis_card_v1.py).
2. **§1 — calendario sin festivos BME.**
   Superada. [`sessions_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/sessions_v1.py)
   usa sesiones de manifiesto para `1d` y semanas ISO para `1wk`, con pruebas de
   festivo, semana completa y semana ausente.
3. **§3 — «El ACK no tiene `profileVersion` inmutable; rollback de un solo
   nivel».** Superada en código: migración
   [`086_analysis_profile_versions.py`](../../../../packages/py/infrastructure/alembic/versions/086_analysis_profile_versions.py),
   versionado inmutable con `parent_version_id`, `parameter_hash`, ACK y
   rollback multinivel
   ([`test_technical_analysis_profile_versions.py`](../../../../packages/py/application/tests/test_technical_analysis_profile_versions.py)).
4. **§3 — «la simulación de mejora no pasa `as_of_bar_date`, `session_dates` ni
   `1h`».** Superada en el bucle actual: [`improvement_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py)
   pasa corte as-of, calendario, timeframe e `intrabar_bars` al resolver el
   desenlace.
5. **§4 — «el −1R de INCONCLUSIVE no se informa aparte».** Superada: el scorecard
   publica `inconclusiveAdverse` separado de `hitRate` y `referenceExpectancyR`
   ([`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)).
6. **§5 — contrato de noticias.** El canal valida `NewsChannelV1`, congela al
   as-of y declara proveedor LLM local o heurística
   ([`technical_analysis_news.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_news.py)).

## Lo que sigue vigente

- Medición ADR-058 v2 cerrada; autoaprendizaje completo no implementado.
- Selección/optimización de familias e indicadores pendiente; bucle B solo prueba
  `(65,35)`, `(70,30)` y `(55,45)`.
- Backlog del pack v2 abierto: RSI en serie plana, fecha de confirmación de
  ZigZag y trazabilidad temporal de pivots.
- Goldens v2 reconciliados (32 passed) y sin cambios; `activationAllowed=false`;
  AUTO/PAPER/LIVE apagados.
