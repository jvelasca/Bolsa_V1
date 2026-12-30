# Bolsa V1

Plataforma personal de gestión bursátil: IBEX, Europa y acciones (sin CFD).

**Stack actual:** React + Vite (frontend) · **FastAPI Python** (API por defecto) · PostgreSQL.

> **Alcance monetario (premisa §7):** toda la operativa —manual, AUTO y en tiempo real— es **SIMULADA** contra un ledger virtual/PAPER. **No se envían órdenes reales a XTB ni a ningún broker.** El día que se habilite dinero real será una fase propia con doble desbloqueo humano y certificación. Ver [`docs/PROJECT_PREMISES.md` §7](./docs/PROJECT_PREMISES.md).

**Producto (estado 2026-12-28 · rama `feat/adr-059-2-demo-empirica` · tag `v2.88.258-beta` · package `2.11.258-beta`):** Plataforma personal con **DINERO VIRTUAL** (ledger PAPER/simulado; no se envían órdenes reales a XTB ni a ningún broker). Incluye mesa diaria **Hoy** (`/mesa`) → **Confirmar** (`/confirm`) → **Operaciones**, **Mercado** (`/trading`) con panel Operativa (IO · ficha técnica ADR-058 · aprendizaje gobernado ADR-059), **Laboratorio** (`/backtests`) con embudo DÍA-D y 8 puertas (incl. `p1` de beneficio neto y costes, ADR-052), espacio **AUTO** (`/auto` · `/auto/simular-valor` · `/auto-monitor`) con Cartera AUTO (ADR-054/057), Walker DÍA-D (ADR-055) y Sim Walk (ADR-056), **Cartera**, **Asesor**, **Fiscal**, **Cuentas** e **Instrumentos**. Auth JWT multi-user (ADR-027) · stack React 19 + FastAPI Python + PostgreSQL. Gobernanza vigente: **AUTO/PAPER/LIVE OFF** por defecto, `activationAllowed=false`, workers AUTO/Sim OFF por defecto, **Gate 0 PIT `BLOCKED`**, mejora empírica del aprendizaje **NO DEMOSTRADA** (`improvementDemonstrated=false`), prerregistro **NO AUTORIZADO**, hold-out **CERRADO**. **No** LIVE capital · `LIVE_EXECUTION_UNLOCKED` default off · LIVE de estudio = LIVE VIRTUAL simulado. Ayuda in-app auditada a 2026-12-28: [`docs/engineering/auditoria-ayuda-2026-12-28.md`](./docs/engineering/auditoria-ayuda-2026-12-28.md) · brecha AUTO: [`docs/engineering/auditoria-brecha-auto-2026-12-16.md`](./docs/engineering/auditoria-brecha-auto-2026-12-16.md). Estado canónico: [`docs/CURRENT_SYSTEM.md`](./docs/CURRENT_SYSTEM.md).
Changelog: [`CHANGELOG.md`](./CHANGELOG.md) · **Sistema actual (SoT corto):** [`docs/CURRENT_SYSTEM.md`](./docs/CURRENT_SYSTEM.md) · **Fuente de coordinación: GitHub** [jvelasca/Bolsa_V1](https://github.com/jvelasca/Bolsa_V1) (`origin/main`) · Estado vivo: [`PROJECT_STATE.md`](./docs/engineering/PROJECT_STATE.md) · Relevo: [`traspaso-relevo-cierre-r13-consolidacion-beta-siguiente-2026-08-22.md`](./docs/engineering/traspaso-relevo-cierre-r13-consolidacion-beta-siguiente-2026-08-22.md) · Premisas: [`PROJECT_PREMISES.md`](./docs/PROJECT_PREMISES.md) · ADR-024: [`024-estudio-supervision-universe`](./docs/adr/024-estudio-supervision-universe.md) · HELP: [`docs/HELP.md`](./docs/HELP.md).

## Requisitos

- Node.js >= 20
- pnpm >= 10
- Python >= 3.11
- Docker Desktop (PostgreSQL local)

## Inicio rápido

```bash
# 1. Instalar dependencias
pnpm install
pnpm test:py:install

# 2. Variables de entorno
cp .env.example .env
cp apps/web/.env.example apps/web/.env

# 3. Base de datos (Docker arranca solo con pnpm dev)
pnpm db:ensure

# 4. Desarrollo — API Python :8000 + Web :5173
pnpm dev
```

- **Web:** http://localhost:5173
- **API:** http://localhost:8000/api/health
- **Docs API:** http://localhost:8000/docs

> **Nota:** La API activa es FastAPI en `:8000`. Usa `pnpm dev` o la config F5 **Bolsa: Dev (pnpm dev)**.  
> Tras pulls de código Python, **reinicia api-python** (rutas Evidence / asOf / CORE-R).

Documentación completa del cutover: [`docs/DEV_STARTUP.md`](./docs/DEV_STARTUP.md) · [`docs/README.md`](./docs/README.md).

## Scripts

| Comando                           | Descripción                                                  |
| --------------------------------- | ------------------------------------------------------------ |
| `pnpm dev`                        | API Python + Web (recomendado)                               |
| `pnpm dev:web`                    | Solo frontend                                                |
| `pnpm dev:log`                    | Igual que dev con logs en `logs/dev/`                        |
| `pnpm test`                       | Tests unitarios frontend                                     |
| `pnpm test:py`                    | Tests Python (API, analytics, market)                        |
| `pnpm test:py:install`            | Instalar paquetes Python editables                           |
| `pnpm test:operativa`             | **DÍA D + CORE-R** (web + py + smoke API opcional)           |
| `pnpm test:operativa:smoke`       | Smoke API live (FA asOf, Evidence, CORE-R)                   |
| `pnpm test:semi`                  | **SEMI DEMO** libro + F3 + geo + cola BD (web + py + smoke)  |
| `pnpm test:semi:smoke`            | Smoke API live cola F3 + propose country                     |
| `pnpm test:decision-spine`        | **Decision Spine** Runtime→Fit→confirm/router (sin API live) |
| `pnpm test:fa`                    | Batería FA / FIE                                             |
| `pnpm test:coach`                 | Embudo / Lista AUTO / CORE-P (+ smoke API opcional)          |
| `pnpm test:coach:smoke`           | Smoke API CORE-P multi-perfil (SKIP si API down)             |
| `pnpm test:coach:api`             | ASGI multi-perfil (DB) + smoke live                          |
| `pnpm health`                     | Health check API (:8000) + Web                               |
| `pnpm db:ensure`                  | Docker + PostgreSQL + seed IBEX                              |
| `pnpm setup`                      | Setup completo del proyecto                                  |
| `pnpm build`                      | Build monorepo                                               |
| `node scripts/dev-api-python.mjs` | Solo API Python                                              |

## Auth

Auth viva = **JWT + cookie HttpOnly** (ADR-027 C). Ver [`docs/CURRENT_SYSTEM.md`](./docs/CURRENT_SYSTEM.md).

`APP_PASSWORD` es un **overlay opcional de login en dev**, no el modelo de auth. En `.env` raíz:

```env
# APP_PASSWORD=mi-clave   # overlay de login en dev (no sustituye JWT)
# APP_AUTH_SECRET=<token aleatorio>  # obligatorio (y nunca 'bolsa-dev-secret') si APP_PASSWORD está definido
```

Sin `APP_PASSWORD` la app entra con el flujo JWT habitual (en local, seed/login de desarrollo). Si activas `APP_PASSWORD`, define `APP_AUTH_SECRET` con un valor aleatorio (p. ej. `python -c "import secrets; print(secrets.token_urlsafe(48))"`); el arranque falla si lo dejas vacío o igual a `bolsa-dev-secret`.

## Docker (PostgreSQL)

Docker **solo** levanta PostgreSQL; la app corre con Node + Python. Ver [`docs/docker.md`](./docs/docker.md).

## Arrancar en Cursor

### Run and Debug

1. Panel **Run and Debug** (`Ctrl+Shift+D`)
2. Configuraciones:
   - **Bolsa: Dev (pnpm dev)** — ✅ API Python + Web (recomendado)
   - **Bolsa: API Python** — solo backend FastAPI
   - **Bolsa: Web** — solo frontend
3. **F5**

## Estructura

```
apps/api-python   → FastAPI REST (API por defecto)
apps/web          → React + shell ProRealTime
packages/py/      → domain, application, infrastructure, analytics, market
packages/shared   → DTOs TypeScript
packages/database → Prisma tooling (seed / generate; DDL = Alembic)
scripts/          → run-dev, db-ensure, health-check, research batteries
docs/             → arquitectura, cutover, ADRs, engineering
```

## Documentación

| Documento                                                                                                                  | Contenido                                      |
| -------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------- |
| [`docs/CURRENT_SYSTEM.md`](./docs/CURRENT_SYSTEM.md)                                                                       | **Sistema actual** (stack, spine, auth, tests) |
| [`docs/HELP.md`](./docs/HELP.md)                                                                                           | Mapa Ayuda ↔ trackers (`HELP_CONTENT_AS_OF = 2026-12-28`)   |
| [`docs/engineering/auditoria-ayuda-2026-12-28.md`](./docs/engineering/auditoria-ayuda-2026-12-28.md)                       | Auditoría de la Ayuda, hallazgos y obsoletos   |
| [`docs/engineering/auditoria-brecha-auto-2026-12-16.md`](./docs/engineering/auditoria-brecha-auto-2026-12-16.md)           | Brecha AUTO (65 requisitos, Gate 0 `BLOCKED`)  |
| [`docs/adr/058-ficha-analisis-tecnico.md`](./docs/adr/058-ficha-analisis-tecnico.md)                                       | Ficha de análisis técnico (ADR-058)            |
| [`docs/adr/059-autoaprendizaje-gobernado-ficha.md`](./docs/adr/059-autoaprendizaje-gobernado-ficha.md)                     | Aprendizaje gobernado (ADR-059)                |
| [`docs/engineering/session-handoff-2026-08-01.md`](./docs/engineering/session-handoff-2026-08-01.md)                       | **Handoff** cierre racha · smoke UI humano     |
| [`docs/engineering/session-handoff-2026-07-31.md`](./docs/engineering/session-handoff-2026-07-31.md)                       | Handoff cierre DÍA D + CORE-R                  |
| [`docs/engineering/operativa-test-plan-2026-07-31.md`](./docs/engineering/operativa-test-plan-2026-07-31.md)               | Plan smoke UI DÍA D + CORE-R                   |
| [`docs/engineering/backtesting-dia-d-premises-2026-07-31.md`](./docs/engineering/backtesting-dia-d-premises-2026-07-31.md) | Premisas DÍA D                                 |
| [`docs/engineering/research-lifecycle.md`](./docs/engineering/research-lifecycle.md)                                       | Flujo BT → Finalistas → Monitor                |
| [`docs/ONBOARDING.md`](./docs/ONBOARDING.md)                                                                               | Guía para nuevos desarrolladores               |
| [`docs/API_REFERENCE.md`](./docs/API_REFERENCE.md)                                                                         | Endpoints HTTP                                 |
| [`docs/UI_PLATFORM.md`](./docs/UI_PLATFORM.md)                                                                             | Shell ProRealTime                              |
| [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md)                                                                           | Capas y diagrama                               |
| [`docs/adr/008-investment-accounts-and-ledger.md`](./docs/adr/008-investment-accounts-and-ledger.md)                       | Cuentas + ledger                               |
| [`docs/LEGACY.md`](./docs/LEGACY.md)                                                                                       | Stack TS archivado (git history)               |
| [`docs/README.md`](./docs/README.md)                                                                                       | Índice completo                                |

## Rutas frontend

`/mesa` (Hoy) · `/trading` (Mercado) · `/confirm` (Confirmar) · `/screeners` (Señales) · `/backtests` (Laboratorio) · `/auto` (Hoy/Operar/Actividad/Cartera/Riesgo/Análisis/Sistema) · `/auto/simular-valor` (Simular valor DÍA-D) · `/auto-monitor` (Monitor AUTO) · `/accounts` · `/operations` · `/history` · `/fiscal` · `/decision-journal`

## Roadmap

- **Cuentas + ledger + comisiones + fiscal** ✓
- **Backtesting embudo + Lista AUTO + Finalistas A/C** ✓ (8 puertas con `p1`, ADR-052)
- **DÍA D v0.11 + CORE-R v1.8** ✓ 2026-07-31 / 2026-08-01
- **FA / FIE** ✓ código (Composite **v1.1** · CAPM Tarjeta v0 · cobertura Yahoo); **smoke UI / checklist APP** pendiente
- **CORE-B Lab** ✓ v0.2 (meseta + familia por horizonte)
- **AUTO (2026-12)** ✓ UI `/auto`, Cartera AUTO v2 (ADR-054/057), Walker DÍA-D (ADR-055), Sim Walk / Simular valor (ADR-056), Monitor AUTO, Ficha de análisis (ADR-058) y aprendizaje gobernado (ADR-059/059.2)
- **Gobernanza 2026-12-28:** AUTO/PAPER/LIVE **OFF** · `activationAllowed=false` · workers OFF · Gate 0 PIT **BLOCKED** · mejora empírica **NO DEMOSTRADA** · prerregistro **NO AUTORIZADO** · hold-out **CERRADO**
- **Pendiente de decisión humana:** fuente sectorial PIT admisible para Gate 0, campaña PAPER/DÍA-D real, roadmap por olas de la auditoría (ver `docs/engineering/auditoria-ayuda-2026-12-28.md`)
- **Congelado:** auto-paper D execute · Lab UI P3–P9 / Belief · CORE-R multi-dispositivo
- **Deuda:** dividendos (solo se recopila historial en instrumento; sin feature de pago/ledger) · `transfer_cash` **eliminado en R-7/B-3 (`7cffaa7`)** por código muerto sin ledger (una futura transferencia trazada reutilizaría `reference_type="transfer"` en `append_cash_movement`; consulte `docs/engineering/traspaso-r7-...`). Auth JWT-only **está viva** (R-12 / ADR-027); no es deuda diferida.
