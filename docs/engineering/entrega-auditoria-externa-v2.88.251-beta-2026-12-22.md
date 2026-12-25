# Entrega para auditoría externa — `v2.88.251-beta`

> **Objeto entregado:** package `2.11.251-beta` (tag `v2.88.251-beta`) sobre
> `feat/dia-d-por-valor-simulador`. Corrector posterior al dictamen preliminar
> **NO CERTIFICABLE** de [`v2.88.250-beta`](./dictamen-preliminar-v2.88.250-beta-2026-12-22.md).
> **Ese tag histórico no se mueve:** sigue en `444760fa0457091efd12e1c09efb2605c9fb951b`.
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa publicada:** tag `v2.88.250-beta` (CI de tag rojo) y, antes,
> `v2.88.247-beta` en `main` (`04796120dc9148faea3963c9b0f295ce0d3a6d8b`).
> **Premisa:** **DINERO VIRTUAL** · `activationAllowed=false` · AUTO/PAPER **OFF**.
> Worker DÍA-D **OFF** por defecto de producto.
> **No fusiona** PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.251-beta` | `package.json` del tag |
| Tag histórico `v2.88.250-beta` inmóvil | `git rev-parse "v2.88.250-beta^{}"` = `444760fa` |
| Release tag CI de `.250` rojo | [run 51045833600](https://github.com/jvelasca/Bolsa_V1/actions/runs/51045833600) |
| Alembic head `083_dd_study_fb_uniq` | `packages/py/infrastructure/alembic/versions/083_dd_study_fb_uniq.py` |
| Lanzador Qt versionado | `apps/launcher/`, `scripts/launch-bolsa.mjs`, `pnpm launcher` |
| Comando **Iniciar APP** | `node scripts/run-dev.mjs` |
| DINERO VIRTUAL | PROJECT_PREMISES |
| `main` intacta | `origin/main` = `04796120` |

Este documento **no** es un dictamen independiente. Es el expediente de la parte autora.

El expediente del Qt **antes** del endurecimiento sigue en
[`lanzador-qt-expediente-local-2026-12-22.md`](./lanzador-qt-expediente-local-2026-12-22.md).
Este sello versiona el lanzador **ya endurecido**.

---

## 1. Índice

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.251/README.md`](./evidence/v2.88.251/README.md) | Qué sella |
| [`evidence/v2.88.251/residual-out-of-scope.md`](./evidence/v2.88.251/residual-out-of-scope.md) | Residual y exclusiones |
| [`CHANGELOG.md`](../../CHANGELOG.md) § `2.11.251-beta` | Declaración |
| [`dictamen-preliminar-v2.88.250-beta-2026-12-22.md`](./dictamen-preliminar-v2.88.250-beta-2026-12-22.md) | Dictamen de entrada `.250` |
| [`entrega-auditoria-externa-v2.88.250-beta-2026-12-22.md`](./entrega-auditoria-externa-v2.88.250-beta-2026-12-22.md) | Expediente histórico `.250` |
| [`lanzador-qt-expediente-local-2026-12-22.md`](./lanzador-qt-expediente-local-2026-12-22.md) | Qt local antes del corrector |
| [ADR-056](../adr/056-dia-d-sim-walk.md) | Sim Walk / DÍA-D |

---

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.251-beta
git rev-parse HEAD
git rev-parse "v2.88.250-beta^{}"
```

Un clon por defecto entrega `main`, que **sigue** en `.247`. El objeto de esta
auditoría es el **tag `.251`**, no `main` y no una rama móvil. El tag `.250`
permanece como sello histórico no certificable.

Diff a revisar: `v2.88.250-beta` → `v2.88.251-beta`.

---

## 3. Diff conceptual `.250` → `.251`

1. **Playwright mock PIT.** El instalador servía `{ data: [] }` para
   `GET /api/dia-d-sim/pit-preflight`; la UI exige `ok === true`. El mock ahora
   entrega un preflight certificable para `universe=value` y `universe=estudio`,
   más un caso negativo. El fail-closed **no** se relaja.
2. **PostgreSQL ciclo de vida.** Los tests A9/zero-human pinean
   `AUTO_ENGINE_SIM_V2=0` y `AUTO_ENGINE_SIM_REAL_PRICE=0` para no heredar el
   entorno del padre. Tras el pin, el rojo restante era `fa_pit_missing`; se
   siembra `statementPack` PIT. El gate FA PIT **no** se relaja.
3. **Worker DÍA-D visible.** `GET /api/dia-d-sim/worker-status`. `POST /runs`
   responde 409 si `canProcess` no es verdadero. La UI no lanza en silencio.
   El default de producto sigue **OFF**.
4. **Arranque Node.** Readiness `/api/health/ready`, latidos de scheduler y cola,
   `.env` antes de `dev:auto`, caché de migraciones con identidad de BD, aborto
   de `DATABASE_URL` remoto, `freePort` sin matar procesos ajenos, apagado Unix
   SIGTERM→SIGKILL.
5. **Limpieza BBVA atómica.** Reconciliación dentro de la transacción; commit
   solo si las postcondiciones pasan. **No** se ejecutó `--apply`.
6. **Lanzador Qt versionado y endurecido.** `pnpm launcher`. Iniciar APP lanza
   `node scripts/run-dev.mjs`. Readiness exige `/ready`, web y workers. AUTO SIM,
   PAPER y DÍA-D se muestran por separado. Compose `restart: "no"`.
7. **Bump** `2.11.250-beta` → `2.11.251-beta` + expediente.

La migración Alembic `083` borra duplicados de `dia_d_study_feedback_journal`;
el downgrade no los restaura. El arranque local puede aplicarla.

---

## 4. Dictámenes económicos (hechos, no promoción)

Los estudios ACS/BBVA/SAN/ITX **siguen REFUTED**. Este corrector **no** reabre
el dictamen económico de `.250`. Publicar `.251` no convierte un estudio
refutado en estrategia operable.

---

## 5. Gates / CI (cita)

El certificador de este sello es el **`Release tag CI` del tag `v2.88.251-beta`**.
Hasta que ese workflow termine, no se declara CI del tag en verde.

El CI de **rama** se espera **antes** de crear el tag. Si el Release tag CI
vuelve a salir rojo, el tag nuevo **tampoco** se mueve.

Verificación local medida el 2026-12-22 (no sustituye el CI remoto):

- lifecycle PG scheduler: **4 passed**
- Playwright mock DÍA-D: **10 passed**
- Vitest panel/simulador: **58 passed**
- Pytest worker/limpieza/DÍA-D/health: **49 passed**
- Arranque `node scripts/run-dev.mjs`: `/api/health/ready` `status=ready`;
  latidos de scheduler y cola; `dev.json` `status=ready`
- UI live: PIT listo en BBVA; el launch no encola por política deshabilitada
  sin confirmar. El caso worker OFF queda cubierto por tests de API/UI.

---

## 6. Qué no certifica

- Independencia: el expediente lo escribe la parte autora.
- Reproducción del motor con la BD local.
- Que `.250` fuera certificable.
- Fusión a `main`.
- Operativa real, AUTO, PAPER o LIVE.
- Encendido silencioso del worker DÍA-D.
- Recapturas PNG `06`–`11`, el borrador BBVA, `.env` o `.venv` del lanzador.

Detalle: [`evidence/v2.88.251/residual-out-of-scope.md`](./evidence/v2.88.251/residual-out-of-scope.md).

---

## 7. Prompt corto

```
Audita v2.88.251-beta (2.11.251-beta) en feat/dia-d-por-valor-simulador.
Checkout el tag, no main (main sigue en v2.88.247-beta).
v2.88.250-beta permanece en 444760fa y no se reetiqueta.
Diff .250→.251:
1) Cierre de CI rojo: Playwright PIT fail-closed y lifecycle-pg con modo pineado.
2) Worker DIA-D visible y POST /runs 409 si no puede procesar. Default OFF.
3) Arranque /api/health/ready + latidos; Qt versionado; Iniciar APP = node scripts/run-dev.mjs.
4) Limpieza BBVA atomica; no se ejecuto --apply.
5) DINERO VIRTUAL; activationAllowed=false; AUTO/PAPER OFF; PR #133 OPEN.
Expediente: entrega-auditoria-externa-v2.88.251-beta-2026-12-22.md
Evidence: evidence/v2.88.251/README.md
```
