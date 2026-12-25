# Anexo de reauditoría — 2026-12-25

Anexo posterior al [README histórico](./README.md), conservado byte a byte
intacto.

Expediente canónico:
[`reauditoria-premisas-2026-12-25`](../reauditoria-premisas-2026-12-25/README.md).

## Afirmaciones superadas

1. **§P0 «T1 y estados terminales» — hueco `1h` umbral-primero sin test.**
   Superada. [`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)
   implementa `threshold_first` como cierre adverso (dos consecutivos →
   `invalidated`; aislado → `threshold_pierced`). Pruebas en
   [`test_analysis_card_v1.py`](../../../../packages/py/analytics/tests/test_analysis_card_v1.py).
2. **§P1 «Otros desvíos» — calendario sin festivos BME.**
   Superada. [`sessions_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/sessions_v1.py)
   usa sesiones del manifiesto para `1d` y semanas ISO para `1wk`, con pruebas
   de festivo, semana completa y semana ausente; sondas 5/5 en
   `scripts/verify/verify_technical_analysis_measurement.py`.
3. **§P1 «Expectancy de referencia» — `-1R` de INCONCLUSIVE no informado
   aparte.** Superada: el scorecard publica `inconclusiveAdverse` separado de
   `hitRate` y `referenceExpectancyR`.
4. **§P1 «Candidato 55/45 y ACK» — identidad de perfil.**
   Superada en código: migración
   [`086_analysis_profile_versions.py`](../../../../packages/py/infrastructure/alembic/versions/086_analysis_profile_versions.py),
   versiones inmutables con padre y huella, ACK y rollback multinivel
   ([`test_technical_analysis_profile_versions.py`](../../../../packages/py/application/tests/test_technical_analysis_profile_versions.py)).

## Lo que sigue vigente

- PIT del replay, reproducibilidad y fichas persistidas: OK.
- Solape de ventanas: el hit rate alto no equivale a rentabilidad; la expectativa
  de referencia y el `-1R` adverso deben leerse aparte.
- Mejora progresiva no demostrada; bucle B solo prueba tres pares de umbral.
- Backlog del pack v2 abierto; `activationAllowed=false`; AUTO/PAPER/LIVE
  apagados.
