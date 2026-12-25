# Anexo de reauditoría — 2026-12-25

Anexo posterior al [README histórico](./README.md), conservado byte a byte
intacto.

Expediente canónico:
[`reauditoria-premisas-2026-12-25`](../reauditoria-premisas-2026-12-25/README.md).

## Afirmaciones superadas

1. **Matriz — «ACK: sin identidad inmutable» y «Rollback: un solo nivel
   `previous`».** Superadas en código: migración
   [`086_analysis_profile_versions.py`](../../../../packages/py/infrastructure/alembic/versions/086_analysis_profile_versions.py)
   y versionado inmutable en
   [`technical_analysis_service.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py),
   con pruebas en
   [`test_technical_analysis_profile_versions.py`](../../../../packages/py/application/tests/test_technical_analysis_profile_versions.py).
2. **§Goldens — indicadores sin golden numérico.** Reconciliado en el expediente
   posterior de goldens del pack: **32 passed** con referencia independiente
   (`analysis_pack_v2_reference.py`, `test_analysis_pack_v2_golden.py`). Los
   goldens v2 no cambiaron.
3. **§PIT por indicador.** Se mantiene OK; la simulación de mejora actual pasa
   corte as-of, calendario y `1h`.

## Lo que sigue vigente

- El laboratorio de mejora **no** selecciona indicadores individuales ni barre
  parámetros/ponderaciones: solo prueba tres pares de umbral `(65,35)`,
  `(70,30)`, `(55,45)`.
- El contrato temporal de ZigZag y pivots sigue en backlog versionado
  ([`backlog-versionado-pack-adr058-2026-12-24.md`](../../backlog-versionado-pack-adr058-2026-12-24.md)):
  RSI en serie plana, fecha de confirmación de ZigZag y OHLC/sesión/`availableAt`
  de pivots; no ejecutado.
- `activationAllowed=false`; AUTO/PAPER/LIVE apagados.
