# Campaña `auto-higiene-heartbeat-2026-12-29` — dictamen PASS técnico de higiene de heartbeats

- **Fecha:** 2026-12-29 (UTC).
- **Naturaleza:** registro documental del dictamen técnico del hallazgo de higiene de heartbeats en tests, tras la implementación y la ejecución completa de la suite Python aislada. **No** modifica código de aplicación, tests, `.env`, tags, PR #132, gobernanza ni campañas históricas hasheadas.
- **Origen:** el hallazgo se documentó en `validation_campaigns/auto-observacion-launcher-2026-12-29/acta.md` (§ «Hallazgo de higiene derivado»). Esa acta y su `hashes.sha256` se conservan sin editar; esta campaña nueva solo actualiza el dictamen del hallazgo de higiene.
- **Árbol:** `HEAD=442c6dabe5c6f0d9961d45f14e8174d88ac99dca`, rama `feat/adr-059-2-demo-empirica`; cambios locales sin commit ni push, tal como se indicó.
- **Dictamen:** **PASS técnico del aislamiento de heartbeats en tests**, con cobertura estática y dinámica verificada. Sustituye el estado anterior «implementado, pendiente de cobertura completa».

## Resultado en una línea

El hallazgo de higiene de heartbeat queda **cerrado técnicamente en el árbol local**: helper compartido, fixture autouse, tripwire AST con resolución de alias y allowlist revisada, migración de Golden Day y A9 al helper, ejecución completa de la suite Python aislada (`8518 passed, 14 skipped, 230 warnings`) y fingerprint del heartbeat histórico inalterado (`sha256=860a38df…`).

**No** implica cierre global de P0, cierre de Ola 1 ni autorización de Ola 2. La gobernanza no cambia.

## Contenido

- `dictamen.md`: dictamen técnico completo (controles, evidencia de ejecución, reservas, efecto sobre dictámenes anteriores, recomendación y dictamen final).
- `checks/REQ-HEARTBEAT-HYGIENE-ISOLATION.json`: ficha estructurada con controles, evidencia, reservas y gobernanza.
- `artifacts/heartbeat-fingerprint.json`: fingerprint verificado de `logs/agent/scheduler-heartbeat.json` tras la suite.
- `artifacts/implementation-files.sha256`: SHA-256 de los cinco ficheros de implementación del hallazgo.
- `logs/test-py-heartbeat-full.log`: salida completa de la ejecución de `pnpm test:py` con el runner aislado.
- `manifest.json`: manifiesto de la campaña.
- `hashes.sha256`: SHA-256 de todos los archivos de la campaña (excepto el propio archivo), en formato `sha256sum`.

## Evidencia de la suite completa

- Comando: `pnpm test:py` (runner `scripts/run-python-tests-isolated.mjs`).
- Resultado: **8.518 passed, 14 skipped, 230 warnings**, duración **871,79 s**.
- Fallos: **0**.
- Conexiones a `bolsa_v1`: **0** (`bolsa_v1 máximo observado=0`); conexiones a la base efímera antes/después `0/0`, máximo `13`.
- Base efímera: `bolsa_v1_test_my8v74bh_1a449f`, **eliminada**.
- Guarda de fingerprints de `logs/agent/*-heartbeat.json`: **sin avisos**; fingerprint inicial y final idéntico.
- Heartbeat histórico `logs/agent/scheduler-heartbeat.json`: `sha256=860a38df136703be9cadb3716949f31334393a8e5dc882fb3e4b07e645298421`, `158` bytes, `mtime UTC 2026-12-29T12:51:11.7443929Z`.

## Implementación cubierta

- `apps/api-python/tests/_process_isolation.py`: helper compartido de aislamiento, fingerprint y auditoría AST.
- `apps/api-python/tests/conftest.py`: fixture autouse `_isolate_process_heartbeat` y guarda de sesión `_guard_process_heartbeat_artifacts`.
- `apps/api-python/tests/test_process_heartbeat_isolation_guard.py`: tripwire AST, allowlist revisada de cinco módulos y tests de la lógica del guardián.
- `apps/api-python/tests/test_golden_day_v2_process_pg.py` y `apps/api-python/tests/test_a9_scheduler_process_pg_zero_human.py`: migrados al helper.

## Reservas declaradas

1. La guarda de fingerprints es una **alarma**, no un bloqueo; los controles preventivos principales son el aislamiento de subprocesos y el tripwire AST.
2. La allowlist de cinco módulos requiere mantenimiento: un nuevo punto de creación de procesos debe ser detectado y revisado.
3. Los **230 warnings** están pendientes de inventario (preexistentes, nuevos y deprecaciones).

## Gobernanza (sin cambios)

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

Invariantes: `activationAllowed=false`; AUTO/PAPER/LIVE OFF; Gate 0 PIT `BLOCKED` (`t0=2026-11-02`); Ruta B y Ola 2 `NO AUTORIZADAS`; dinero virtual; PR #132 no aprobada e intacta; sin cambios de código de aplicación, `.env`, tags ni campañas históricas.
