# Anexo de reauditoría — 2026-12-25

Anexo posterior al [README histórico](./README.md), conservado byte a byte
intacto junto con su dictamen recibido. No reescribe el contraste; declara qué
afirmaciones quedan superadas por el código de `v2.88.254-beta`.

Expediente canónico:
[`reauditoria-premisas-2026-12-25`](../reauditoria-premisas-2026-12-25/README.md).

## Afirmaciones superadas

1. **§1 — «huecos residuales ... camino `1h` con umbral primero ... calendario
   laborable sin festivos BME».**
   Superadas. [`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)
   implementa `threshold_first`; [`sessions_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/sessions_v1.py)
   aplica manifiesto de sesiones (festivos BME) y semanas ISO. Pruebas:
   [`test_analysis_card_v1.py`](../../../../packages/py/analytics/tests/test_analysis_card_v1.py)
   y sondas de medición 5/5.
2. **§4 y tabla consolidada — «ACK inmutable pendiente; perfil sin
   `profileVersion`; rollback de un solo `previous`».**
   Superada en código: migración
   [`086_analysis_profile_versions.py`](../../../../packages/py/infrastructure/alembic/versions/086_analysis_profile_versions.py),
   versiones inmutables con padre y huella, ACK y rollback multinivel
   ([`technical_analysis_service.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py),
   [`test_technical_analysis_profile_versions.py`](../../../../packages/py/application/tests/test_technical_analysis_profile_versions.py)).
3. **§1 — `-1R` de INCONCLUSIVE.** Informado aparte en el scorecard versionado
   (`inconclusiveAdverse`).
4. **Noticias.** El canal con contrato `NewsChannelV1` y congelación as-of está
   implementado y probado
   ([`technical_analysis_news.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_news.py)).

## Lo que sigue vigente

- La medición de ADR-058 v2 no se reabre.
- El aprendizaje completo no está implementado; ADR-059.2 sigue cerrada.
- Selección/optimización de indicadores, generalización y mejora longitudinal:
  pendientes/no demostradas.
- Backlog del pack v2 abierto; `activationAllowed=false`; AUTO/PAPER/LIVE
  apagados.
