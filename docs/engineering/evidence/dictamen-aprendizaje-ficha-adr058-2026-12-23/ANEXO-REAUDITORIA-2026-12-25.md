# Anexo de reauditoría — 2026-12-25

Anexo posterior al [README histórico](./README.md), conservado byte a byte
intacto junto con el dictamen recibido.

Expediente canónico:
[`reauditoria-premisas-2026-12-25`](../reauditoria-premisas-2026-12-25/README.md).

## Afirmaciones superadas

1. **§2 «Huecos ya declarados» — perfil sin `profileVersion` inmutable y rollback
   de un solo nivel `previous`.**
   Superada en código: migración
   [`086_analysis_profile_versions.py`](../../../../packages/py/infrastructure/alembic/versions/086_analysis_profile_versions.py)
   y versionado en [`technical_analysis_service.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)
   (`parent_version_id`, `parameter_hash`, ACK, veto y rollback a cualquier
   versión anterior). Pruebas:
   [`test_technical_analysis_profile_versions.py`](../../../../packages/py/application/tests/test_technical_analysis_profile_versions.py).
2. **§3 tabla — «diagnóstico por activo, régimen, horizonte, dirección y familia:
   no implementado».** Superado por ADR-059.1
   ([`learning_feed_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/learning_feed_v1.py),
   migración `085_analysis_outcome_feed`).
3. **§2 — noticias y simulación.** El canal de noticias valida contrato
   `NewsChannelV1`; la simulación de mejora actual pasa corte as-of, calendario,
   timeframe e `intrabar_bars`; el scorecard versionado separa `-1R` adverso.
4. **§1 / §2 — «threshold_first» y «festivos BME».** Implementados y probados en
   `v2.88.254-beta` ([`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py),
   [`sessions_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/sessions_v1.py)).

## Lo que sigue vigente

- El autoaprendizaje completo del texto original sigue sin implementar y no
  debe implementarse sin gobernanza nueva.
- El bucle B solo prueba `(65,35)`, `(70,30)` y `(55,45)`, con puertas y ACK
  humano; `integratesAutomatically=false`.
- ADR-059.2 (hipótesis) y la selección/optimización de indicadores no están
  implementadas.
- No hay evidencia longitudinal de mejora; el hit rate alto no es rentabilidad.
- `activationAllowed=false`; AUTO/PAPER/LIVE apagados.
