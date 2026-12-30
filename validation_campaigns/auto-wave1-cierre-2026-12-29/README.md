# Campaña `auto-wave1-cierre-2026-12-29` — fichas y cierre condicionado Ola 1

- **Fecha:** 2026-12-29 (UTC)
- **Árbol:** `HEAD=442c6dabe5c6f0d9961d45f14e8174d88ac99dca`, rama `feat/adr-059-2-demo-empirica`; diff canónico `sha256=e481740e5e1dbcd1876faea6d4843aa5462df4b2432cd20879b4b22b122fbad8`.
- **Naturaleza:** fichas de cierre por requisito de Ola 1 y decisión condicionada de `closureApplied`, tras re-baseline `auto-rebaseline-2026-12-29` y paquete P0/smoke `auto-p0-cierre-2026-12-29`.
- **Matriz histórica:** `docs/engineering/auditoria-maestra-auto-2026-12-16.md` **no se modifica**; conserva `0/65` como cifra oficial histórica. La matriz derivada vive en `auto-rebaseline-2026-12-29/matriz-derivada-ola1.md`.
- **Invariantes:** `activationAllowed=false`; AUTO/PAPER/LIVE OFF; Gate 0 PIT `BLOCKED` (`t0=2026-11-02`); Ruta B `NO AUTORIZADA`; Ola 2 `NO AUTORIZADA`; dinero virtual; PR #132 no aprobada e intacta; sin cambios de código de aplicación, `.env`, tags ni campañas históricas.
- **Regla de cierre:** cada requisito solo pasa a `closureApplied=true` si cumple las **seis condiciones** del protocolo §3.2 y el **verificador independiente** lo confirma. Por defecto `closureApplied=false`.

## Contenido

- `fichas/A-01.md`, `A-02.md`, `A-03.md`, `A-05.md`, `A-07.md`, `A-09.md`, `A-10.md`: fichas de cierre.
- `checks/closure-decisions.json`: decisión estructurada por requisito (seis condiciones, `closureApplied`, invariantes).
- `dictamen.md`: resumen del cierre condicionado de Ola 1.
- `verificacion-independiente.md` y `artifacts/independent-verdict.json`: dictamen del verificador independiente.
- `verify_evidence.py`: verificador automático de integridad (hashes, JUnit, smoke, CLIs, decisiones e invariantes).
- `build_hashes.py`: generador de `hashes.sha256` por campaña.
- `artifacts/verificacion-automatica.json`: salida del verificador automático.
- `hashes.sha256`: SHA-256 de todos los archivos de esta campaña (excepto el propio archivo).

## Resultado

- **Verificador independiente:** `PARTIAL_CLOSURE_CONFIRMED_WITH_CAVEATS` (subagente adversarial de IA; no afirma identidad humana ni sustituye aceptación formal de gobernanza).
- **`closureApplied=true`:** `A-02`, `A-07`, `A-09` (3/7), con los matices de alcance registrados en `checks/closure-decisions.json` y las fichas (H-04/H-08 abiertos globalmente; eventos auxiliares del journal sin `dataQuality`; generador de calendarios `--check` no ejecutable por falta de `exchange_calendars`, NO PASS).
- **`closureApplied=false`:** `A-01`, `A-03`, `A-05`, `A-10` por condición 5 (Gate 0 PIT `BLOCKED`, dependencias PIT reales/FX y ausencia de dictamen de gobernanza que cierre `H-A01-ISO-01`/A-01).
- **Ola 1:** `wave1ClosureApplied=false`; cierre parcial 3/7, **no** cerrada globalmente. Matriz histórica intacta (`0/65`).
- **P0/smoke:** evidencia técnica PASS con reservas; `p0Certified=false`.
- **Gate 0 PIT `BLOCKED`; Ruta B y Ola 2 `NO AUTORIZADAS`; `activationAllowed=false`; AUTO/PAPER/LIVE OFF; dinero virtual.** Nada de esto autoriza activación.
