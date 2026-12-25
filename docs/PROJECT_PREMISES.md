# Premisas de proyecto — Bolsa V1

> **AsOf:** 2026-08-22 · **AsOf (operativa §5):** 2026-10-03 · **AsOf (prioridades de producto §6):** 2026-10-08 · **AsOf (alcance monetario §7):** 2026-10-19 · **AsOf (§7.5 cartera AUTO + walker DÍA-D):** 2026-12-11 · **AsOf (§7.6 cartera AUTO autónoma y DÍA-D integral):** 2026-12-15 · **AsOf (§7.7 viaje DÍA-D por valor):** 2026-12-19  
> **Qué es:** reglas de producto y de ingeniería que aplican a **todo** el monorepo.  
> **Para quién:** equipo, auditores externos, quien retome el código.  
> No sustituye ADRs: las ADRs deciden arquitectura; estas premisas fijan _cómo se trabaja y se documenta_.

---

## ⭐ PREMISAS ESENCIALES ACTUALES (2026-08-22) — leer primero en TODO trabajo

> **AsOf:** 2026-08-22 · **Fuente de coordinación:** GitHub [`jvelasca/Bolsa_V1`](https://github.com/jvelasca/Bolsa_V1) rama **`main`**. SHA vivo = `git fetch && git rev-parse origin/main` → **`5edbcb5`**. Tag **`v1.5.0-beta` → `5e52bd6`** · tag **`v1.3.0` → `b778292`** intacto · **BETA / NO en producción**.
> **Contexto:** R-9 · R-10/v1.2.1 · R-11/v1.3.0 · **R-12 CERRADAS**. Relevo UNO+DOS ejecutados. Ciclo vivo: **R-13** (`docs/engineering/plan-r13-consolidacion-beta-2026-08-22.md`).
> **Ancla anti-alucinación:** `docs/engineering/estado-verificado-auditoria-vs-main-2026-08-21.md`. Una auditoría externa del 2026-08-21 evaluó `75e8c23` (14 commits atrás de `49ecbcd`); una re-auditoría posterior evaluó ~`49ecbcd` y **no ve** Relevo UNO/DOS. El SHA que un agente debe usar es **`origin/main` + `PROJECT_STATE.md` / backlog §0**, no un SHA histórico incrustado en un traspaso.
> **Idea del proyecto (invariante de producto):** embudo backtesting científico → IA gobernada (LLM propone, motor determinista decide) → confirmación humana → paper. Integridad financiera y trazabilidad son el valor central. Se puede refactorizar lo que haga falta **mientras se preserve esa idea**.

### Ciclo R-13 (refuerza E1–E9; no las sustituye)

- **GitHub es la fuente de coordinación.** SHA de partida R-13: **`5edbcb5`**. Verificar `git rev-parse origin/main`. Working tree ≠ estado.
- **Serie por defecto.** Una fase = un subagente. Paralelo solo con ficheros disjuntos y sin pisar estado vivo. Tests en cada fase de código. Coordinador re-verifica file:line + batería (no se fía del reporte).
- **Relevo de chat:** al saturarse, cerrar y abrir otro pegando `traspaso-relevo-r13-apertura-2026-08-22.md` + firma. Documento manda.
- **R-12 CERRADA** (reparación post-auditoría). No repetir gates ni AUTH ya en `main`.
- **Track B producto BLOQUEADO** (god-page / Research→Radar) hasta OK línea a línea.
- **Gates no auto:** purge `pending-delete` (E8 N, ventana V2) · apply F7b prod · tag `v1.6.0-beta` · `PAPER_D_EXECUTE` · gobernanza IA · `contract:gen` salvo fase.

### Ciclo R-12 (histórico — CERRADO 2026-08-22)

R-12 entregó Track A–C, R12-409, EXEC-B-CONC, R12-SCHED, R12-ACCOUNTS, R12-AUTH F1–F10+F8b–F8e, F7b local, F7c, JWT-only. Plan: [`engineering/plan-r12-auditoria-ux-2026-08-21.md`](./engineering/plan-r12-auditoria-ux-2026-08-21.md). Relevo histórico: `traspaso-relevo-r12-apertura-2026-08-21.md`.

### E1. Nada se implementa sin plan aprobado

- Todo cambio de código corre bajo el **plan profundo R-9** (o fase acotada explicitada) aprobado por el **propietario/usuario**.
- **No** se lanza implementación "en caliente"; primero se documenta la fase, el alcance, la batería y el riesgo en `/docs`.
- Cualquier alteración de contrato HTTP / esquema DB / DTO compartido se tramita como **fase propia** (nunca colateral de otra).

### E2. Ejecución por subagentes acotados (control de contexto y saturación)

- **Una fase = un subagente acotado** con brief explícito (contexto, archivos exactos, qué **NO** tocar, batería esperada, obligación de escribir el resultado en backlog/traspaso).
- **Máx. ~3 subagentes en paralelo por chat** y con **alcances disjuntos** (ficheros distintos). Inyectar en cada brief el **mapa de consumidores/llamadas ya verificado** para que no re-descubran call-sites ni alucinen.
- El coordinador (agente principal) **nunca** se fía del reporte de un subagente: contrasta cada diff/resultado contra el código y la batería reales antes de proponer commit.
- Si el contexto de un chat se satura, **cerrar el hilo** y abrir otro **pegando el texto de relevo** (doc + bloque de estado verificado), nunca adivinar el estado de memoria.

### E3. Anti-alucinación / anti-pérdida de contexto

- Todo hallazgo, commit, test o resultado afirmado por un subagente se **verifica contra código/datos reales (file:line)**. Sin evidencia reproducible → se rechaza y se re-pide.
- En cada relevo de chat se genera un **texto de paso** con **estado verificado** (HEAD, rama, árbol, CI) para que el siguiente chat arranque sin asumir.
- **Documento manda**: si un subagente reporta algo que contradice el backlog/PROJECT_STATE, el **documento** es fuente de verdad y se reconsidera antes de tocar código.

### E4. Aprobación del usuario por commit

- No auto-commitear ni auto-pushear. Cada commit se propone y se espera aprobación explícita del propietario.
- Rama `main` **protegida**: push requiere aprobación nativa.

### E5. Documentación y DOCSTRINGS obligatorios

- Todo cambio relevante se documenta en la capa que corresponde: `docs/` para producto/decisión/auditoría/ADR; **docstring de módulo + símbolos públicos** al crear/tocar código (norma del [code-documentation-standard](./engineering/code-documentation-standard-2026-08-03.md)).
- Medirlos con `python scripts/research/docstring_coverage_report.py` cuando se toque una zona.
- Los cambios de contrato HTTP se reflejan en schemas + OpenAPI y, si aplica, en `API_REFERENCE.md`.

### E6. Tests / scripts de verificación en cada fase

- **Toda corrección lleva su TEST o SCRIPT de verificación**, no solo "el código compila". Especialmente para: idempotencia, concurrencia/locking, rollback, invariantes de ledger, migración desde DB limpia y desde DB existente, arranque multi-worker, aislamiento entre cuentas.
- La batería mínima por fase (§4 de este archivo) es **obligatoria** y la re-verifica el coordinador.

### E7. La integridad financiera y la separación de cuentas son el objetivo inmediato

- Antes de ampliar ML/IA o features nuevas se cierra el núcleo financiero determinista (R-9): idempotencia aislada por cuenta, request-fingerprint, orden de custody-commit, invariantes DB, validación estricta de DTOs.
- **No tocar salvo decisión explícita:** gobernanza IA · `pending-delete` de riesgo alto. (**R-8C.2 / R12-SCHED** cerrado `5e52bd6` — no reabrir layout de workers sin fase.)

### E8. Limpieza de código/doc obsoleto (criterio §4 de este archivo)

- Solo se elimina lo que cumple: **0 imports** en `apps/`+`packages/` (excl. tests que validan el alias) · **no depende de storage/localStorage** por nombre · battery/typecheck verdes tras quitar.
- Código/documentos obsoletos se mueven/marcan (no se pierde evidencia) y se revisan los que ya no reflejan la realidad (p. ej. deuda ya resuelta).

### E9. Backlog como fuente de verdad del "trabajo por delante"

- `docs/engineering/backlog-trabajo-2026-08-20.md` **es** la única fuente de verdad del estado de fases. Leer antes de abrir (read-first) y actualizar al cerrar (update-last). Igual para `PROJECT_STATE.md`.

---

## 0. Índice de premisas

| Premisa                                               | Documento                                                                                                                                               |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **PREMISAS ESENCIALES ACTUALES (E1–E9 + ciclo R-12)** | ⭐§0-este-archivo · [plan R-12](./engineering/plan-r12-auditoria-ux-2026-08-21.md) · [plan R-9](./engineering/plan-r9-refactor-hardening-2026-08-20.md) |
| **Documentar todo** (docs + código)                   | §1 de este archivo · [code-documentation-standard](./engineering/code-documentation-standard-2026-08-03.md)                                             |
| UI configurable → `localStorage`                      | [UI_PREFS_LOCALSTORAGE.md](./UI_PREFS_LOCALSTORAGE.md)                                                                                                  |
| Responsive (chart / trading)                          | [RESPONSIVE_PREMISES.md](./RESPONSIVE_PREMISES.md)                                                                                                      |
| Cuentas DEMO vs Paper                                 | [account-premises-demo-vs-paper-2026-07-31.md](./engineering/account-premises-demo-vs-paper-2026-07-31.md)                                              |
| Backtesting DÍA D                                     | [backtesting-dia-d-premises-2026-07-31.md](./engineering/backtesting-dia-d-premises-2026-07-31.md)                                                      |
| **Viaje DÍA-D por valor (estudio largo + realimentación)** | §7.7 de este archivo · [premisa](./engineering/viaje-en-el-tiempo-dia-d-premisa-estudio-2026-12-19.md) · [ADR-056](./adr/056-dia-d-sim-walk.md) |
| LAB ≠ TRADING                                         | [ADR-019](./adr/019-dual-universes-lab-vs-trading.md) · [diseño](./engineering/dual-universes-lab-trading-design-2026-08-02.md)                         |
| Freeze post-auditorías                                | [post-audit-decision-freeze-2026-08-03.md](./engineering/post-audit-decision-freeze-2026-08-03.md)                                                      |
| Orquestación / relevo / anti-alucinación (R-8)        | §4 de este archivo · [plan R-8](./engineering/plan-r8-prevencion-riesgo-2026-08-20.md)                                                                  |
| **Operativa AUTO/PAPER (ventana forward + `DÍA-D AUTO`)** | §5 de este archivo · [runbook de la ventana](./engineering/runbook-ventana-forward-v2.78-2026-09-27.md) · [criterio de salida `-beta`](./engineering/criterio-salida-beta-2026-10-01.md)                                                       |
| **Prioridades de producto (operativa diaria · entrada/salida · estrategia/indicadores · DÍA-D)** | §6 de este archivo · [auditoría operativa diaria](./engineering/auditoria-operativa-auto-fase-2-2026-10-08.md)                                           |
| **Análisis diario del valor en DECISIÓN (tendencia · indicadores Lab · entrada/salida)** | §6.4 de este archivo · [arquitectura](./engineering/analisis-diario-operativa-mercado-2026-11-10.md) |
| **Alcance monetario: operativa SIEMPRE simulada (ninguna orden real a XTB ni a ningún broker)** | §7 de este archivo · [auditoría de aislamiento XTB](./engineering/auditoria-aislamiento-ejecucion-xtb-2026-10-14.md) · `apps/web/src/features/auto/auto-reality.ts` |
| **Cartera AUTO completamente autónoma y evaluación histórica integral (Fase 0, diseño)** | §7.6 de este archivo · [ADR-057](./adr/057-cartera-auto-autonoma.md) · [diseño Fase 0](./engineering/diseno-cartera-auto-fase-0-2026-12-15.md) |
| **Auditoría profundizada AUTO (H1 identidad de estrategia · blindaje SIM · DÍA-D · bucle diario)** | [auditoría profundizada AUTO](./engineering/auditoria-profundizada-auto-h1-sim-dia-d-2026-10-11.md)                                                     |
| **Plan/ejecución `v2.88.107-beta` (H1 identidad EXACTA de la estrategia ejecutada = `presetKey`)** | [plan + pivote](./engineering/plan-v2-88-107-h1-identidad-estrategia-2026-10-11.md) · [evidencia](./engineering/evidence/v2.88.107/README.md) |
| **Remediación `v2.88.108-beta` (H1: no se fabrica identidad en discovery + durabilidad real del sello en PG)** | [evidencia](./engineering/evidence/v2.88.108/README.md) |

Entrada auditoría: [audit-pack-post-audits-2026-08-03.md](./engineering/audit-pack-post-audits-2026-08-03.md).  
Índice ingeniería (docs): [engineering-index-2026-08-03.md](./engineering/engineering-index-2026-08-03.md).  
Round 2 externas: [audit-ext-round2-triage-2026-08-03.md](./engineering/audit-ext-round2-triage-2026-08-03.md).  
**Round 3 — motor Estudio (ratificado O3-C):** [audit-ext-round3-triage-estudio-motor-2026-08-04.md](./engineering/audit-ext-round3-triage-estudio-motor-2026-08-04.md) · [ADR-022](./adr/022-estudio-daily-opinion-motor.md).  
Brief de entrada (histórico): [audit-brief-estudio-motor-operativo-2026-08-04.md](./engineering/audit-brief-estudio-motor-operativo-2026-08-04.md).  
Respuesta auditoría 1 (gaps A/B): [audit1-response-ingest-fie-2026-08-03.md](./engineering/audit1-response-ingest-fie-2026-08-03.md).

---

## 1. Premisa — Documentar todo (producto **y** código)

### Regla

**Todo cambio relevante se documenta en la capa que corresponde.** No se considera “hecho” un feature o fix de dominio si solo existe el código.

| Capa                            | Obligatorio                                                | Dónde                                                                                                       |
| ------------------------------- | ---------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| Producto / decisión / auditoría | Sí, si cambia comportamiento visible, contratos o política | `docs/` · HELP · trackers · ADR si aplica                                                                   |
| Contrato HTTP                   | Sí (schemas + OpenAPI)                                     | `bolsa_api/schemas/*` · [API_REFERENCE.md](./API_REFERENCE.md) si el endpoint es público                    |
| Comportamiento interno          | Sí (forward-only)                                          | **Docstrings** de módulo y símbolos públicos · JSDoc en exports de `@bolsa/shared` / helpers de dominio     |
| Ops / flags                     | Sí                                                         | [github-credentials-and-ops.md](./engineering/github-credentials-and-ops.md) §9 · freeze si cambia política |

### Docstrings / JSDoc

Detalle normativo: [code-documentation-standard-2026-08-03.md](./engineering/code-documentation-standard-2026-08-03.md).

Resumen:

1. Al **crear o tocar** código público: docstring de módulo + de clase/función pública (Python); JSDoc breve en exports de dominio (TS).
2. **Forward-only:** no reescribir histórico solo por docs (misma filosofía que no reescribir \(K\)).
3. Lotes 1–4 de cobertura Lab/API/application **cerrados** (2026-08-03); lo nuevo sigue la regla al tocarse.
4. Medición: `python scripts/research/docstring_coverage_report.py`.

### Qué no exige esta premisa

- Docstring en cada getter trivial, test o componente UI puramente presentacional.
- Duplicar un ADR dentro del código (el docstring dice _qué hace_; el ADR _por qué del sistema_).
- Documentar secretos, tokens o `.env` reales en el repo.

### Consecuencia para PRs

Un PR que introduce API, use-case, indicador o ruta nueva **incluye** docs de producto/HELP si cambia la experiencia, **y** docstrings/JSDoc en los símbolos públicos tocados.

---

## 2. Otras reglas globales (recordatorio)

- Identificadores de código/commits en **inglés**; UI y docs de producto en **español**.
- Decisiones de arquitectura → ADR en `docs/adr/`.
- BD = fuente de verdad de mercado/ledger; Yahoo/XTB solo actualizan.
- API por defecto: Python `:8000`.
- Preferencias UI → `localStorage` ([premisa](./UI_PREFS_LOCALSTORAGE.md)).

---

## 3. Visibilidad del repositorio

Repo GitHub: `https://github.com/jvelasca/Bolsa_V1` — **público** (2026-08-03) para que auditorías externas lean código + `docs/` sin invitación.

Secretos (`.env`, tokens, `.secrets/`) **nunca** van al remoto. Ver [github-credentials-and-ops.md](./engineering/github-credentials-and-ops.md).

---

## 4. Premisa — Orquestación, relevo de chat y anti-alucinación (ratificada R-8, 2026-08-20)

> Norma transversal para **toda** ejecución multi-fase con subagentes. Ratifica protocolos ya dispersos
> (`backlog-trabajo-*.md §5`, `PROJECT_STATE.md §5`, `engineering-index` protocolo recurrente) como premisa única
> de proyecto. Detalle y fases: [`engineering/plan-r8-prevencion-riesgo-2026-08-20.md`](./engineering/plan-r8-prevencion-riesgo-2026-08-20.md).

### Reglas

1. **Read-first obligatorio.** Cada chat/subagente lee `engineering/backlog-trabajo-2026-08-20.md` §0 y §1 antes de tocar nada. Si no coincide con el repo → **parar y re-leer**; nunca seguir por inercia.
2. **Una fase = un subagente acotado** + brief explícito (contexto, archivos exactos, alcance/qué NO tocar, batería esperada, órden de escribir el resultado en el backlog/traspaso al terminar).
3. **El subagente no se auto-aprueba.** El coordinador revisa diff + batería antes de proponer commit al usuario.
4. **Aprobación del usuario por commit.** No auto-commitear sin aprobación.
5. **Batería mínima por fase:** py → `ruff check packages/py apps/api-python --config pyproject.toml` (0) · mypy de ficheros en gate CI · pytest de la zona · `git status` acotado; web → `pnpm --filter @bolsa/web typecheck`+`lint`+`build` (+`test` si toca FE); global → `pnpm test` + CI + `contract:check` si se toca contrato.
6. **Control de saturación:** máx. ~3 subagentes en paralelo por chat. Si el contexto se llena, **cerrar el hilo** y abrir otro pegando el texto de relevo del traspaso + backlog.
7. **Verificación adversarial anti-alucinación:** cualquier afirmación de un subagente (file:line, commit, test, resultado) se contrasta **contra código/datos reales** antes de aceptarla. Sin evidencia reproducible → se rechaza.
8. **Firma de estado en cada relevo:** todo texto de traspaso incluye bloque "estado verificado" (HEAD, rama, árbol, CI) para que el siguiente chat arranque sin adivinar.

### Criterio de borrado de código/doc obsoleto (fase R-8D)

1. Cero imports en `apps/` + `packages/` (excl. tests que solo validan el alias).
2. No hay lectura de storage/localStorage que dependa del nombre.
3. Battery / typecheck verdes tras quitar.
   (Patrón: `engineering/pending-delete/README.md`.)

---

## 5. Premisa — Operativa AUTO/PAPER (ventana forward + bucle de realimentación `DÍA-D AUTO`)

> **Ratificada 2026-10-03** (tramo `v2.88.30`…`v2.88.34`). Gobierna **cómo se opera y se mide** el motor
> AUTO en `PAPER` — **sin tocar el motor**. Comandos: [runbook de la ventana](./engineering/runbook-ventana-forward-v2.78-2026-09-27.md) §0/§10/§11 ·
> entorno: [arranque de la ventana PAPER](./engineering/arranque-ventana-paper-operativa-2026-09-27.md).
> Vía a **versión estable**: [criterio de salida de `-beta`](./engineering/criterio-salida-beta-2026-10-01.md) (`G1`–`G7`).

### 5.1 Reglas duras

1. **Operar ≠ programar.** La ventana `PAPER` es una fase **operativa**: **no** se bajan umbrales, **no** se
   fuerza el gobernador, **no** se backdatea `created_at`.
2. **El cubo de calendario sale del reloj de pared.** `sim_fill_finance_context.created_at` es material
   **durable**; un replay/sandbox (reloj inyectado) **no** fabrica cubos ⇒ `≥4 días` / `≥2 episodios` /
   `≥32 ciclos` (`P3-2`/`P3-3`) **solo** se acreditan **operando días reales**.
3. **Freeze por hash, fail-closed.** El runner pinnea el **árbol de código** por hash
   (`git rev-parse "HEAD:apps" "HEAD:packages"`); si el árbol se mueve declara `TREE_MOVED` y **aborta**.
   Re-anclar el freeze es parte de **cada** sello que mueve el árbol.
4. **Un hueco no es un cero.** Un dato no medido viaja `NO MEDIDO`/`None`, **nunca** `0` (`0` = «no pasó
   nada», que **sí** es una medición). Aplica al Monitor AUTO, al `DÍA-D AUTO` y al feedback por valor.
5. **Advisory.** El feedback y los paneles **informan**; el humano decide. No cambian motor, umbrales,
   `TOP_N`, allocation ni pesos A/B. La detección de divergencia de software es **heurística** (pasos
   deterministas), **no** una prueba de bug.
6. **Nada peligroso armado por accidente.** `LIVE_EXECUTION_UNLOCKED` **off** · `PAPER_D_EXECUTE` **off** ·
   thaw **no** · kill switch y `checkExitPermission` con sus suites verdes.
7. **Interruptores solo en el `env` del proceso hijo.** `AUTO_ENGINE_SIM_REAL_PRICE` (**`1`** en la ventana
   PAPER — precio real medido; **`0`** en el sandbox `DÍA-D AUTO` — precio inyectado) y
   `AUTO_OPERATIONAL_AUDIT=1` (hechos durables) se inyectan **solo** en el entorno del proceso; exportarlos
   en la shell contamina las suites PG (precio ausente ⇒ `HOLD` fail-closed ⇒ **falso rojo**).

### 5.2 `DÍA-D AUTO` — bucle de realimentación por valor (advisory, read-only)

El `DÍA-D AUTO` (`v2.88.33`/`v2.88.34`) sitúa el motor en una **ventana `D0..D1`** con reloj/precio
inyectados y stores **en memoria** (cuarentena). Por cada instrumento agrega lo **declarado** (replay
hermético), lo **ejecutado** (hechos durables, leídos read-only) y el **OOS real** posterior, y sirve el
resultado por `GET /api/auto/dia-d-feedback[/{window}]` (read-only) y en `/auto-monitor` (sub-vista
**«Feedback por valor»**). Incluye un **catálogo de errores** `SOFTWARE`/`OPERATIONAL`/`DATA`
(vocabulario existente de `auto_reason_codes`/`market_operability`).

**Cuatro capas de veredicto (NO son equivalentes).** El resultado de DÍA-D **no** es un único `CONFIRMED`:
son **cuatro capas independientes**, de la más débil (¿hay ventana suficiente?) a la más fuerte
(¿hay evidencia PAPER?). Ninguna se promociona a la siguiente.

```mermaid
flowchart TD
    V["VENTANA · window_gate"] -->|"READY / INCONCLUSIVE"| R["RECONCILIACION declarado vs ejecutado · dia_d_auto"]
    R -->|"MATCH / PARTIAL / DIVERGENT / NOT_MEASURED"| O["EVIDENCIA OOS · dia_d_auto_feedback"]
    O -->|"OOS_SUPPORTED / MIXED / REFUTED / NOT_MEASURED"| P["EVIDENCIA PAPER (ejecucion real)"]
    P -->|"CONFIRMED reservado · hoy NO se emite"| C["Confirmacion de la operativa"]
```

- **Regla dura de no-equivalencia:** `READY ≠ CONFIRMED` · `MATCH ≠ CONFIRMED` · `OOS_SUPPORTED ≠ CONFIRMED`.
  La evidencia OOS del REPLAY **no** acredita la ejecución PAPER.
- **`CONFIRMED` está reservado y hoy NO se emite:** `dia_d_auto_feedback.py` solo emite
  `OOS_SUPPORTED`/`MIXED`/`REFUTED`/`NOT_MEASURED`, y el gate `window_gate` usa `READY`/`INCONCLUSIVE`.
  Solo la evidencia PAPER que cumpla su contrato podrá emitirlo.

- **`Δ motor = 0` (alcance O-3):** la afirmación es lo que el **replay mide en el camino que el replay
  ejercita** — el barrido **conduce** el motor con stores en memoria y compara el artefacto byte a byte.
  **No** certifica que el árbol del motor quede intacto fuera de ese camino:
  - `auto_simulation_worker.py` **sí** cambió en `.175` (ruta del placeholder `KILL_STATE_UNREADABLE`,
    `packagesHash` `741ed1a8…` → `7091cc8d…`) y en R-1 (re-persistencia del HALT local). Esos deltas se
    **declaran** y se cubren con `test_p1b_*` / las pruebas PG de R-1, no con el digest.
  - El digest idéntico **no** debe leerse como «el árbol del motor es byte-idéntico al del sello anterior».
  - Cierre de condiciones: [`cierre-condiciones-r1-u1-o3-2026-11-02.md`](./engineering/cierre-condiciones-r1-u1-o3-2026-11-02.md).
- **El suelo de muestra se declara, no se relaja** (`MIN_VALUE_CYCLES = 5`): muestras pequeñas ⇒
  `NOT_MEASURED` será **frecuente**.
- **El veredicto de cada capa se recalcula sin cambiar código** en cuanto la ventana PAPER opere esos `D`.
- **El gate global `window_gate` (capa VENTANA) es la autoridad** sobre la ventana; las capas de evidencia
  por valor son un **complemento**, no un sustituto.

---

## 6. Premisa — Prioridades de producto (operativa diaria · entrada/salida · estrategia/indicadores · DÍA-D)

> **Ratificada 2026-10-08** (propietario). Fija **qué es prioritario** en el producto. Complementa §5
> (que gobierna **cómo se opera y se mide** AUTO/PAPER) y no la sustituye. Origen: reorden de la FASE 3
> tras la [auditoría operativa FASE 2](./engineering/auditoria-operativa-auto-fase-2-2026-10-08.md) y su
> [plan (PARKED)](./engineering/plan-cierre-operativa-auto-2026-10-08.md).

El foco de producto son **cuatro prioridades**, por este orden. Toda mejora se juzga por si acerca a
ellas; la completitud contable retrospectiva **no** es el objetivo (es deuda declarada, §6.3).

### 6.1 Las cuatro prioridades

| # | Prioridad | Qué significa | Verificación (falsable) |
| --- | --- | --- | --- |
| **P1** | **Operativa ganadora en rango diario** | La operativa objetivo gana en **timeframe diario**; es la vara de producto. | Existe evidencia con R/expectancy en la ventana diaria, citando su `K` y su intervalo de confianza. |
| **P2** | **Claridad del punto de entrada y salida** | Toda propuesta/posición indica de forma **inequívoca** el punto/zona de **entrada** y el de **salida** (stop y objetivo) en primer nivel, sin que el usuario interprete el gráfico. | La superficie de primer nivel muestra entrada y salida; si falta una, se declara «Sin dato todavía». |
| **P3** | **Estrategia confirmada con los mejores indicadores** | La operativa se apoya en una estrategia **confirmada por evidencia**, y los **indicadores detectados** que la sustentan son visibles como razón. | La superficie declara la estrategia y los indicadores que la sustentan; sin confirmación, se declara. |
| **P4** | **Evaluación DÍA-D** (sobre todo) | La comparación **declarado vs ejecutado vs OOS real** es la comprobación central de que la estrategia se sostiene; ninguna operativa se da por buena sin re-medir DÍA-D. | La superficie cita la **capa de evidencia real** con su ventana (`READY`/`INCONCLUSIVE` · `MATCH`/`PARTIAL`/`DIVERGENT` · `OOS_SUPPORTED`/`MIXED`/`REFUTED`); **`CONFIRMED` está reservado a PAPER y no se emite** (§5.2). |

### 6.2 Invariante preservado (no es prioridad nueva)

La separación estricta **SIM/virtual vs dinero real XTB** (§5.1 · `apps/web/src/features/auto/auto-reality.ts`)
sigue vigente y **no** la relajan estas prioridades.

### 6.3 Qué mueve P1–P4 (y qué no)

- **Mueve:** claridad de entrada/salida a primer nivel, visibilidad de estrategia e indicadores que la
  sustentan, y la **re-medición DÍA-D** como criterio de confianza.
- **No mueve (deuda declarada):** `PortfolioDecision` durable, materialización de posición por operación
  y P&L realizado agregado. El [plan de cierre de motor](./engineering/plan-cierre-operativa-auto-2026-10-08.md)
  queda **PARKED**; se retoma **solo si** un pilar P1–P4 lo exige.
- **Regla dura:** ninguna prioridad se resuelve fabricando datos. Sin medición ⇒ «Sin dato todavía» (§5.1.4).

### 6.4 Análisis diario del valor (Estudio) — capa única de lectura

> **Ratificada 2026-11-10** (propietario). Da «luz» al mar de datos de DECISIÓN:
> un solo relato diario por valor, reutilizable en MERCADO · OPERATIVA, `HOY` y Screeners.

El panel DECISIÓN muestra **cuatro lecturas** para el valor del gráfico, en este orden:

| Capa | Qué dice | Fuente canónica |
| --- | --- | --- |
| **Tendencia** | Régimen del valor: fuertemente alcista / alcista / neutra-rango / bajista / fuertemente bajista (corto plazo) y estructura de fondo (SMA). | `study.trends` (+ `study.indicators` como base declarada) |
| **Seguimiento Lab** | Con qué estrategia #1 y con qué **indicadores optimizados** se está siguiendo el valor, su evidencia y la razón del coach. | `instrument-strategy-top` (slot #1) + `definition.indicatorSpecs` |
| **Entrada** | Momento y niveles de entrada (disparador, entrada, stop, T1/T2, distancia, R:R) cuando no hay posición. | `OperationalPlanViewV1` vía `useInstrumentOperationalContext` |
| **Salida** | Escalera de salida cuando hay posición: stop vigente, T1/T2 (tocado/gestionado), trailing sugerido, R no realizado e invalidación. | `OperationalPlanViewV1` + `MercadoTrailingCopyV1` |

Reglas duras:

1. **Una sola fuente por dato.** La banda no calcula tendencia, régimen ni indicadores: proyecta
   artefactos ya producidos. Prohibido duplicar motores o deducir indicadores del catálogo del gráfico.
2. **Solo valores en Estudio.** Fuera de Estudio no hay seguimiento diario: se declara («Sin seguimiento
   diario: fuera de Estudio») y se ofrece añadirlo; nunca se muestra un parte diario inventado.
3. **UNKNOWN ≠ 0.** Lo que falta se declara en `gaps` («Sin análisis diario todavía», «Parte diario
   caducado», «Sin Finalista #1 todavía», «Estrategia sin indicadores declarados»).
4. **Trailing ≠ stop vigente.** El trailing es sugerencia; el stop operativo conserva la autoridad
   (§A.9 · `resolveMercadoTrailingCopy`).
5. **Ranking ≠ BUY.** La banda informa; la firma sigue en Confirm.

El modelo es `InstrumentDailyAnalysisV1` / `buildInstrumentDailyAnalysis`
(`packages/shared/src/cognitive/instrument-daily-analysis.ts`); la banda es
`OperativaAnalisisDiario` (`apps/web/src/features/trading/operativa-analisis-diario.tsx`).
Ver [arquitectura del análisis diario](./engineering/analisis-diario-operativa-mercado-2026-11-10.md).

La ficha de análisis técnico ([ADR-058](./adr/058-ficha-analisis-tecnico.md)) se añade a esa
banda. Publica dirección, porcentajes por familia, umbral, objetivos, R:R y estado.
Una tasa alta de OBJETIVO ALCANZADO no es operativa ganadora. No sustituye el Dictamen
ni el plan operativo, y no es una orden.

---

## 7. Premisa — Alcance monetario: la operativa es SIEMPRE simulada (2026-10-19)

> **Ratificada 2026-10-19** (propietario). Fija el **alcance monetario** de todo el producto mientras
> esta premisa no se revise. Complementa §5 (cómo se opera y se mide) y §6 (prioridades de producto);
> **no** las sustituye y **no** las relaja.

### 7.1 Regla dura (invariante de producto)

**Ninguna ruta del producto envía órdenes reales a XTB ni a ningún otro broker.** Toda la operativa
—manual, semiautomática, **AUTO**, en **tiempo real**, con cualquier cuenta y con cualquier apariencia
de la UI— se ejecuta contra un **ledger virtual / PAPER**. El dinero es **simulado**.

Esta regla aplica aunque la cuenta activa sea de tipo `live`: el **tipo de cuenta no cambia el modo de
ejecución de AUTO** (§6.2 · `apps/web/src/features/auto/auto-reality.ts`).

### 7.2 Qué la hace cumplir hoy (falsable, `file:line`)

| Barrera | Estado por defecto | Ancla |
| --- | --- | --- |
| `LIVE_EXECUTION_UNLOCKED` / `LIVE_EXECUTION_AUTHORIZED` | **off** (doble llave humana) | `packages/py/application/src/bolsa_application/live_execution_runtime.py` |
| `PAPER_D_EXECUTE` | **off** | §5.1.6 de este archivo |
| `broker_venue` | **`paper`** (live es opt-in explícito) | `packages/py/infrastructure/src/bolsa_infrastructure/config.py` |
| `SimOnlyScope` (permiso positivo SIM-only) | Exigido en el punto de movimiento de dinero | `packages/py/application/src/bolsa_application/simulated_finance.py` |
| Dry-run de la propuesta diaria | `execute: False` ⇒ no hay orden | `packages/py/application/src/bolsa_application/estudio_daily_ops.py` |
| Kill switch | Veta el submit | `packages/py/application/src/bolsa_application/risk_runtime.py` |
| Banner de realidad en UI | `DINERO VIRTUAL` · `AUTO DEMO` · `No envía órdenes a XTB` | `apps/web/src/features/auto/auto-reality.ts` |

Detalle y cierre de huecos: [auditoría de aislamiento de ejecución XTB](./engineering/auditoria-aislamiento-ejecucion-xtb-2026-10-14.md).

### 7.3 Matiz de honestidad (lo que esta premisa NO afirma)

- **No** es una imposibilidad estructural del código: es una **política ratificada** sostenida por
  *defaults* fail-closed y barreras verificadas. Un cambio de `env` **no** basta (doble llave), pero la
  frontera del **bridge** es externa al repo y no se certifica aquí.
- Que la UI funcione **no** demuestra rentabilidad; que DÍA-D emita un veredicto **no** demuestra
  ejecución real; que AUTO use un ledger virtual **no** certifica por sí solo que ningún camino del
  despliegue pueda alcanzar dinero real.

### 7.4 Cuándo y cómo se revisaría

Habilitar dinero real es una **fase propia** (nunca colateral), y exige como mínimo: revisión de esta
premisa por el propietario, doble desbloqueo humano, `broker_venue=live`, certificación específica y
evidencia PAPER acorde al §5.2. Hasta entonces, **cualquier texto de UI o de documentación que sugiera
órdenes reales es un defecto**, no una funcionalidad pendiente.

### 7.5 Extensión 2026-12-11 — Cartera AUTO self-feeding + walker DÍA-D (realidad C)

> Ratificada con el propietario en el plan de sellos `2.11.195`–`198`. **No** relaja §7.1–§7.4.

| Decisión | Contenido | Ancla |
| --- | --- | --- |
| Dinero | Sigue siendo **solo ledger virtual / PAPER** (`DINERO VIRTUAL`) | §7.1 · [ADR-054](./adr/054-portfolio-auto-self-feeding.md) |
| Autonomía cartera | Política servidor + auto-adopt/rotate + feedback gobernado; **workers AUTO OFF** por defecto; sin broker real. Desde `2.11.199` el motor **lee** la política; desde `2.11.200` también **consume** freeze/pesos del feedback | ADR-054 · sellos `2.11.195`–`197` / wire `2.11.199`–`200` |
| Contraste DÍA-D walker | **Realidad C:** planificado vs **mercado** (OHLCV/B&H) **y** **libro AUTO** (histórico vs contrafactual desde T0) | [ADR-055](./adr/055-dia-d-walk-calendario-realidad-c.md) · `2.11.198` |
| Simulador DÍA-D (Sim Walk) | Motor day-by-day point-in-time sobre política guardada; S1 Modo A (`run_mode_a`, libro virtual, fill D+1, `hindsight`); no escribe operativa | [ADR-056](./adr/056-dia-d-sim-walk.md) · `2.11.216` |
| Walker | Calendario T0→D0,D1,… read-only; **no** escribe BD; **no** encola workers; hueco ≠ 0 | Monitor AUTO `mode=walk` · `/api/auto/dia-d-walk*` |
| FeedbackMode | `off` / `advisory` / `governed`; el walker es **advisory** (medición), no escritor | ADR-054 · ADR-055 |

### 7.6 Extensión 2026-12-15 — Cartera AUTO completamente autónoma y evaluación histórica integral (Fase 0, pendiente de aprobación)

> Propuesta de diseño Fase 0 sobre la referencia sellada `v2.88.247-beta`
> (`04796120dc9148faea3963c9b0f295ce0d3a6d8b`). **No implementada**; no cambia
> código, configuración, datos, ramas ni tags. **No** relaja §7.1–§7.5.
> Detalle: [ADR-057](./adr/057-cartera-auto-autonoma.md) ·
> [diseño Fase 0](./engineering/diseno-cartera-auto-fase-0-2026-12-15.md).

1. **AUTO virtual gestiona el ciclo completo.** AUTO decide compras, ventas,
   posiciones, caja y rebalanceo dentro del simulador y ejecuta contra el libro
   virtual (`DINERO VIRTUAL`). Workers AUTO, Sim Walk y `PAPER_D_EXECUTE`
   siguen **OFF por defecto**; kill-switch y barreras SIM se conservan. Nada de
   esto autoriza dinero real ni XTB.
2. **Capital de referencia explícito y magnitudes separadas.** Cada cartera
   tiene `C_ref` (capital inicial virtual configurable, bloqueado al armar
   política/run), `D_t` (capital desplegable), caja, exposición bruta, riesgo
   comprometido y equity, que no son intercambiables. El riesgo por operación y
   el presupuesto global de riesgo se calculan **siempre sobre `C_ref`**. La
   reinversión es opt-in y híbrida: solo beneficios **realizados netos de
   costes** pueden incrementar `D_t`, con histéresis y tope (propuesta: 25 % de
   umbral, 5 pp de histéresis y 50 % de `C_ref` de incremento máximo). El umbral
   es de **activación del desbloqueo del beneficio realizado acumulado**: al
   cruzarlo se desbloquea todo `R_t` acumulado, no solo el exceso (con
   `C_ref=100.000 €` y `R_t=26.000 €`, `D_t=126.000 €` si el equity lo permite).
   `profitReinvestEnabled=false` por defecto conserva la política histórica de
   capital fijo; activar la reinversión y sus parámetros exige aprobación
   expresa. Si se pierde el umbral se congela nueva exposición, sin forzar
   ventas.
3. **Distribución y diversificación gestionadas en conjunto.** La cartera usa
   posiciones objetivo (`targetPositions` es un objetivo, nunca obligación),
   peso objetivo, peso máximo por valor, exposición máxima sectorial y control
   de correlación positiva con ventana PIT, mínimo de observaciones y control de
   concentración por grupos correlacionados formados por componentes conexas
   transitivas (una conexión indirecta A-B-C integra A y C en el mismo grupo
   aunque su correlación directa no alcance `0.60`; el tope agregado se aplica
   al grupo completo y el veto par a par por `> 0.80` es un control separado).
   Un asignador determinista versionado (`Asignador v1`) reparte el presupuesto
   entre todas las oportunidades elegibles con orden canónico independiente del
   orden de entrada (sustituye el consumo FIFO), puede comprar menos y
   **mantener caja**, y no compra por rellenar huecos. Los scores de estrategias
   distintas no se comparan ni se traducen en euros sin normalización PIT común:
   la prioridad numérica solo ordena si todas las candidatas elegibles
   comparten el mismo contrato de normalización pre-registrado y congelado
   (`normalizationId`/`normalizationVersion`/`specHash`; la igualdad de rango no
   basta), con clave `(-prioridad, strategyKey, strategyVersion, instrumentId,
   signalId)`; si al menos una candidata carece de ese contrato, la prioridad se
   excluye de todo el orden, también dentro de una misma estrategia, y se usa la
   clave estable sin prioridad registrando `priority_not_normalized` y
   `orderMode`. Duplicados y eliminaciones se resuelven por la misma clave
   (gana la menor; cae la mayor). Un tamaño resultante inferior a la compra
   mínima se veta; nunca se sube artificialmente para alcanzarla. Las ventas
   previstas para la apertura de
   D+1 no financian compras de esa apertura hasta que el fill de venta esté
   confirmado y la caja esté disponible.
4. **Ventas de protección y ventas discrecionales separadas, con gate común.**
   Las salidas de protección/cierre obligatorio (stop, trailing, invalidación,
   cierre forzado, kill/lifecycle) tienen prioridad absoluta, cierran la
   posición completa y **nunca** quedan bloqueadas por `sellNotionalMin`,
   `sellNotionalMax`, banda de rebalanceo o umbral de rotación. Las ventas
   discrecionales/de rebalanceo sí están sujetas a rango económico, histéresis
   y coste. Todas las ventas atraviesan un gate común de política (cierre de
   G1); una salida obligatoria bloqueada se registra como incidente, no se
   convierte silenciosamente en HOLD.
5. **Aprendizaje en tres circuitos separados y promoción gobernada.** Se
   distinguen aprendizaje operativo, estratégico y de cartera; comparten
   evidencias, pero no modifican simultáneamente las reglas que se están
   evaluando ni los `LabThresholds` globales. El ciclo es registrar resultados
   → construir candidatas en LAB → evaluar en DÍA-D PIT → comparar con la
   activa → validar con muestras independientes → proponer promoción/rotación
   gobernada → conservar versión y trazabilidad. `activationAllowed` permanece
   falso. El nombre histórico de la señal se renombra conceptualmente a
   `dia_d_oos_supported` (OOS/replay), que **no** es `PAPER_CONFIRMED`; la
   rotación de mandatos debe ser durable y auditada.
6. **DÍA-D integral de 4–5 años, continuo y sin lookahead.** El recorrido largo
   usa un único `C_ref`, un único libro virtual y un único historial de
   posiciones, caja, reservas, `R_t`/`D_t` y feedback; la división interna en
   bloques es de ejecución/reanudación con checkpoint durable e idempotente y no
   de simulaciones anuales independientes. El `inputHash` incluye política,
   capital, modo, T0/T1, calendario y mercado, zona horaria, costes, seed,
   versiones de código/esquema/dependencias y de modelos de indicadores, hashes
   de barras históricas, manifiesto de acciones corporativas y versiones de
   fuentes; el snapshot de datos se conserva inmutable por hash para que
   correcciones retrospectivas del proveedor no alteren la reproducción original.
   Debe reconstruir universo y sector point-in-time (`Universe(D)`,
   `sector_at(D)`) sin usar el universo actual como si siempre hubiera existido;
   el gate de Fase 3 exige identificadores estables, fechas verificables de
   alta/baja, cambios de ticker/absorciones/deslistados, sector histórico,
   splits/dividendos y procedencia/cobertura de fuentes; si faltan, declara
   `universePitGap`/`sectorPitGap` y el resultado queda `parcial` o
   `no_certificable`. El benchmark declara `benchmarkBasis` (retorno total con
   dividendos o, si solo hay precios, `price_return` no comparable). Modo A =
   `hindsight`; Modo B = `walk-forward` con pool top-K fijado en T0 y
   `trial_score_cpcv_v1`, que **no** es LAB optimize completo (sin grid
   search/PBO CSCV) y cuya limitación de cobertura (solo reselección entre
   candidatas conocidas en T0) debe verse en UI e informe.
7. **Cada jornada reconstruible y explicable.** La UI debe mostrar con un único
   cursor temporal: lo que sabía la APP al cierre de D, lo que decidió AUTO
   (compras, ventas, vetos, capital, riesgo y justificación), lo que hizo el
   mercado y lo que ocurrió en el libro (fills, posiciones, caja, costes,
   P&L y comparación histórica). El journal incluye compras, ventas, vetos y
   oportunidades descartadas; el simulador debe parsear y mostrar también
   `exitReasonCodes`, `fills`, `approvedSells` y las claves correctas de
   comparación.
8. **Comparación con capas separadas.** Se comparan por separado simulación,
   mercado real, libro histórico AUTO y evidencia PAPER. El Walker DÍA-D
   (ADR-055) sigue siendo observacional/read-only; el Sim Walk (ADR-056) es el
   motor que ejecuta día a día y no escribe operativa real.
9. **Qué significa «estrategia o cartera ganadora».** Solo se declara con
   evidencia independiente suficiente, consistencia entre épocas/muestras y
   comparación con alternativas; no basta un retorno positivo en cuatro años.
   La cartera tiene veredicto propio (robusta, en observación, no validada,
   refutada, pendiente de PAPER), distinto del veredicto de cada estrategia. Los
   criterios numéricos del veredicto de cartera (rentabilidad neta frente a
   benchmark de retorno total, drawdown porcentual pico-a-valle, expectancy,
   profit factor, operaciones cerradas computables, épocas cerradas no
   solapadas, consistencia entre periodos/regímenes, OOS y precedencia cerrada
   de degradación/refutación) se detallan como propuesta en el diseño §10.4,
   junto con sus definiciones operativas: la independencia estadística es una
   propiedad de diseño verificable más un control conservador de dependencia
   residual (`rho+`, `n_eff >= 12`), no una inferencia automática por contar
   operaciones o épocas; la unidad primaria de inferencia es la época cerrada no
   solapada pre-anclada (como máximo una observación agregada por época,
   bootstrap por bloques de época); `>= 30` operaciones cerradas computables son
   mínimo de actividad, no réplicas independientes; el denominador del 60 % de
   consistencia son las épocas cerradas planificadas (las `sin_muestra` cuentan
   como no consistentes); drawdown porcentual pico-a-valle y precedencia de
   `refutada` sobre `en_observacion`; quedan pendientes de aprobación y no se
   habilita promoción gobernada sin ese contrato.
10. **Tres hechos distintos.** Que AUTO proponga una operación, que la
    simulación la ejecute y que una estrategia demuestre resultados son hechos
    separados. Ningún resultado de replay autoriza dinero real ni equivale a
    confirmación PAPER; AUTO virtual, PAPER, DÍA-D, OOS y cualquier integración
    XTB se mantienen separados.
11. **Alcance y fases.** Este apartado fija el diseño de Fase 0; la
    implementación (política completa y asignador, gestión autónoma, DÍA-D
    histórico, UI/informe y aprendizaje gobernado) solo se abre tras aprobar el
    diseño y en fases cerradas. La versión `v2.88.247-beta` permanece sellada.

### 7.7 Extensión 2026-12-19 — Viaje DÍA-D por valor (estudio largo)

> Ratificada con el propietario. **No** relaja §7.1–§7.6. Detalle:
> [premisa del estudio](./engineering/viaje-en-el-tiempo-dia-d-premisa-estudio-2026-12-19.md).

1. **Propósito.** El viaje por valor reconstruye cómo habría operado la APP
   (embudo, TOP-3, Lab, mandato #1, compras/ventas, FA) desde D hasta hoy, en
   dinero virtual, y realimenta la operativa.
2. **Calidad primero.** Sin identidad, venue, barras certificadas y `adj_close`
   declarado, el estudio largo no se lanza.
3. **Dos experimentos.** Contrafactual (reglas de hoy hacia atrás) y
   walk-forward (embudo ≤ D). Nunca un solo equity mezclado.
4. **Horizonte.** Lo limita el mercado certificado, no la fecha del primer
   `research_trials`. Pedir 5 años y obtener ~36 sesiones por recorte de ledger
   no es este estudio.
5. **Un libro, opera #1.** #2 y #3 son sucesión. Re-embudo semanal o por
   degradación. FA distress veta compra.
6. **Realimentación.** Tras run certificable, cambios virtuales automáticos con
   diario detallado. Run parcial no escribe. No es PAPER ni dinero real.
7. **LAB Verificar D→hoy** sigue siendo otro instrumento (#1 congelada, sin
   re-Lab en C).
8. **Cartera AUTO 4–5 años** (§7.6) va **después** del estudio por valor y
   solo con universo certificado.

---

_Premisas vivas: al añadir una regla transversal, enlázala en §0 y anúnciala en [HELP.md](./HELP.md) / [README.md](./README.md)._
