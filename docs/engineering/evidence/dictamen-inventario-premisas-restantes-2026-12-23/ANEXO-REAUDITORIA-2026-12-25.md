# Anexo de reauditoría — 2026-12-25

Anexo posterior al [README histórico](./README.md), conservado byte a byte
intacto. El dictamen recibido y el contraste original no se reescriben.

Expediente canónico:
[`reauditoria-premisas-2026-12-25`](../reauditoria-premisas-2026-12-25/README.md).

## Afirmaciones superadas

1. **§2 — huecos residuales «camino `1h` con umbral primero sin test» y
   «calendario laborable sin festivos BME».**
   Superadas. [`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)
   implementa `threshold_first` (adverso, dos consecutivos invalidan, aislado
   cierra `threshold_pierced`);
   [`sessions_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/sessions_v1.py)
   usa manifiesto de sesiones (festivos BME) y semanas ISO. Pruebas en
   [`test_analysis_card_v1.py`](../../../../packages/py/analytics/tests/test_analysis_card_v1.py)
   y sondas `verify_technical_analysis_measurement.py` 5/5.
2. **§3 y §4 — «sin `profileVersion` inmutable; rollback de un solo
   `previous`».** Superada en código: migración
   [`086_analysis_profile_versions.py`](../../../../packages/py/infrastructure/alembic/versions/086_analysis_profile_versions.py),
   `parent_version_id`, `parameter_hash`, ACK y rollback multinivel con pruebas
   en [`test_technical_analysis_profile_versions.py`](../../../../packages/py/application/tests/test_technical_analysis_profile_versions.py).
3. **§2 y §4 — `-1R` de INCONCLUSIVE no informado aparte.** Superada: el
   scorecard versionado incluye `inconclusiveAdverse` separado
   ([`scorecard_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/scorecard_v1.py)).

## Lo que sigue vigente

- ADR-058 v2 cerrado; ADR-059.1 implementado; ADR-059.2 sin abrir.
- El corte vivo citado en el README histórico (ledger vacío) fue sustituido por
  los ciclos posteriores; la sonda de solo lectura del 2026-12-25 confirma
  10 filas de ledger, 6 fichas `in_progress`, `closedOperable=0` y revisión
  `086_analysis_profile_versions` (ver expediente canónico).
- Aprendizaje completo, selección/optimización y generalización: no
  demostrados.
- Backlog del pack v2 abierto; `activationAllowed=false`; AUTO/PAPER/LIVE
  apagados.
