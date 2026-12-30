# Dictamen técnico — higiene de heartbeats en tests (PASS técnico)

- **Campaña:** `validation_campaigns/auto-higiene-heartbeat-2026-12-29/`
- **Fecha:** 2026-12-29 (UTC)
- **Árbol:** `HEAD=442c6dabe5c6f0d9961d45f14e8174d88ac99dca`, rama `feat/adr-059-2-demo-empirica`; cambios locales sin commit ni push.
- **Cambio de dictamen:** el hallazgo de higiene de heartbeat pasa de «implementado, pendiente de cobertura completa» a **«PASS técnico, cobertura estática y dinámica verificada»**, según los resultados comunicados.
- **Origen del hallazgo:** `validation_campaigns/auto-observacion-launcher-2026-12-29/acta.md` (§ «Hallazgo de higiene derivado»). Esa acta y su `hashes.sha256` no se modifican.

La mejora es importante porque ya no depende únicamente de corregir los dos tests que originaron el problema: incorpora un mecanismo reutilizable, un tripwire AST y una comprobación de efectos sobre los heartbeats reales.

## 1. Dictamen técnico

**PASS TÉCNICO** — Aislamiento de heartbeats en tests de procesos.

| Control | Resultado |
| --- | --- |
| Helper compartido de aislamiento | PASS |
| Fixture autouse | PASS |
| Auditoría AST de creación de procesos | PASS focalizado |
| Resolución de alias de importación | Incluida |
| Allowlist de módulos | Verificada por tests |
| Validación de argumentos `env=` | PASS focalizado |
| Golden Day y A9 | Migrados al helper |
| Fingerprint de heartbeats | Sin cambios |
| Ruff y `py_compile` | PASS |
| Suite Python completa | PASS |

### Implementación cubierta

- `apps/api-python/tests/_process_isolation.py`: helper compartido con constantes (`PROCESS_HEARTBEAT_DIR_ENV`, `REPO_HEARTBEAT_DIR`, `REVIEWED_PROCESS_MODULES`), utilidades de aislamiento (`isolated_process_heartbeat_dir`, `pin_process_heartbeat`, `ensure_process_heartbeat_isolated`, `assert_process_heartbeat_isolated`), fingerprint (`fingerprint_heartbeats`, `changed_heartbeats`) y auditoría AST (`find_process_creation_calls`, `audit_process_creation_source`, `audit_tests_tree`).
- `apps/api-python/tests/conftest.py`: fixture autouse `_isolate_process_heartbeat` que redirige `BOLSA_PROCESS_HEARTBEAT_DIR` a un temporal por test, y guarda de sesión `_guard_process_heartbeat_artifacts` que compara el fingerprint de `logs/agent/*-heartbeat.json` antes y después.
- `apps/api-python/tests/test_process_heartbeat_isolation_guard.py`: tripwire estático, allowlist revisada de cinco módulos y pruebas de la lógica del escáner, del helper y del fingerprint, sin lanzar procesos.
- `apps/api-python/tests/test_golden_day_v2_process_pg.py` y `apps/api-python/tests/test_a9_scheduler_process_pg_zero_human.py`: migrados al helper compartido.

Los SHA-256 de estos cinco ficheros se registran en `artifacts/implementation-files.sha256`.

## 2. Evidencia de ejecución completa

| Métrica | Valor |
| --- | --- |
| Tests Python superados | **8.518** |
| Fallos | **0** |
| Saltados | **14** |
| Warnings | **230** |
| Duración | **871,79 s** |

- Comando: `pnpm test:py` con el runner aislado `scripts/run-python-tests-isolated.mjs`.
- Salida completa persistida: `logs/test-py-heartbeat-full.log`.
- Conexiones observadas a `bolsa_v1`: **0** (`bolsa_v1 máximo observado=0`). Conexiones a la base efímera antes/después `0/0`, máximo durante la ejecución `13`.
- Base efímera: `bolsa_v1_test_my8v74bh_1a449f`, creada, migrada y **eliminada**.
- Guarda de fingerprints: **sin avisos**. Fingerprint inicial y final: idéntico.
- Heartbeat histórico `logs/agent/scheduler-heartbeat.json` inalterado:
  - `sha256`: `860a38df136703be9cadb3716949f31334393a8e5dc882fb3e4b07e645298421`
  - tamaño: `158` bytes
  - `mtime UTC`: `2026-12-29T12:51:11.7443929Z` (`mtime_ns=1798548671744392900`)

Esto aporta una comprobación concreta de que la suite no volvió a sobrescribir ese artefacto. El fingerprint verificado se conserva en `artifacts/heartbeat-fingerprint.json`.

## 3. Reservas técnicas que conservo

No encuentro en los resultados comunicados una razón para rechazar la implementación. Sí mantengo tres precisiones:

1. La guarda de fingerprints es una **alarma, no un bloqueo**. Su carácter no vinculante es comprensible porque un stack vivo puede escribir en el mismo directorio. El aislamiento de los subprocesos y el tripwire AST son los controles preventivos principales.
2. La allowlist de cinco módulos necesita mantenimiento. Si aparece un nuevo punto de creación de procesos, el tripwire debe detectar el cambio y obligar a revisarlo.
3. Los **230 warnings** deben inventariarse. No invalidan el PASS de tests, pero conviene distinguir warnings preexistentes, warnings nuevos y posibles problemas deprecados.

## 4. Efecto sobre los dictámenes anteriores

Hay que actualizar el hallazgo de heartbeat, pero no trasladar automáticamente ese PASS a P0 ni a Ola 1.

| Elemento | Estado |
| --- | --- |
| Higiene de heartbeat | **PASS técnico** |
| F-01 — aislamiento PostgreSQL | PASS técnico condicionado |
| P0 certificado | `p0Certified=false` |
| Ola 1 | Cierre parcial 3/7 |
| `wave1ClosureApplied` | `false` |
| Gate 0 PIT | `BLOCKED` |
| Ruta B / Ola 2 | NO AUTORIZADAS |
| `activationAllowed` | `false` |
| AUTO/PAPER | OFF |
| Commit / push | No realizados |

La suite completa aporta evidencia nueva y valiosa, pero no elimina por sí sola las reservas anteriores sobre los bypass de aislamiento, la monitorización de conexiones y la limpieza ante terminación abrupta.

## 5. Recomendación

Considero cerrado técnicamente el hallazgo de higiene de heartbeat en el árbol local, con estas evidencias:

- Helper compartido y tripwire AST.
- Tests focalizados satisfactorios.
- Suite Python completa satisfactoria.
- Fingerprint histórico inalterado.

No haría más cambios de código para este hallazgo salvo que aparezca una nueva ruta de creación de procesos no cubierta.

## Dictamen final

**PASS técnico del aislamiento de heartbeats en tests.** No implica cierre global de P0, cierre de Ola 1 ni autorización de Ola 2. El árbol sigue sin commit ni push, tal como se ha indicado.
