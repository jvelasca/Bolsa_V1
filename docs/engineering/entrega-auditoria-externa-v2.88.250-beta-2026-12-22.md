# Entrega para auditoría externa — `v2.88.250-beta`

> **Objeto entregado:** package `2.11.250-beta` (tag `v2.88.250-beta`) sobre
> `feat/dia-d-por-valor-simulador`. Primer tag GitHub después de `v2.88.247-beta`.
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa:** tag `v2.88.247-beta` en `main` (`04796120dc9148faea3963c9b0f295ce0d3a6d8b`).
> Ese tag no tiene GitHub Release.
> **Premisa:** **DINERO VIRTUAL** · `activationAllowed=false` · AUTO/PAPER **OFF**.
> **No fusiona** PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.250-beta` | `package.json` del tag |
| Último tag previo `v2.88.247-beta` | `git tag` / GitHub |
| 248/249 fueron bumps de package **sin tag** | CHANGELOG `2.11.248` / `2.11.249` + ausencia de tags remotos |
| Alembic head `083_dd_study_fb_uniq` | `packages/py/infrastructure/alembic/versions/083_dd_study_fb_uniq.py` |
| Estudios ACS/BBVA/SAN/ITX **REFUTED** | actas y JSON de `evidence/dia-d-estudio-2026-12-19/` |
| ESTUDIO 35 BME listos / 45 no-BME bloqueados | `preflight-estudio-2026-12-21.json` |
| DINERO VIRTUAL | PROJECT_PREMISES |
| `main` intacta | `origin/main` = `04796120` |

Este documento **no** es un dictamen independiente. Es el expediente de la parte autora.

---

## 1. Índice

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.250/README.md`](./evidence/v2.88.250/README.md) | Qué sella |
| [`evidence/v2.88.250/residual-out-of-scope.md`](./evidence/v2.88.250/residual-out-of-scope.md) | Residual y exclusiones |
| [`CHANGELOG.md`](../../CHANGELOG.md) § `2.11.250-beta` | Declaración |
| [`evidence/dia-d-estudio-2026-12-19/verificacion.md`](./evidence/dia-d-estudio-2026-12-19/verificacion.md) | Diario de verificación del estudio |
| Actas ACS / BBVA / SAN / BME-33 | Cierres por valor |
| Guías BBVA / SAN / BME-33 | Cómo verificar hashes y JSON |
| [`audit-pack-a01-7f91ce37-2026-12-17.md`](./audit-pack-a01-7f91ce37-2026-12-17.md) | A-01 sobre package 249 |
| [`audit-pack-remediacion-a51bff10-2026-12-18.md`](./audit-pack-remediacion-a51bff10-2026-12-18.md) | Remediación Docker/ESLint/E2E/A-07 |
| [ADR-056](../adr/056-dia-d-sim-walk.md) | Sim Walk / DÍA-D |

---

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.250-beta
git rev-parse HEAD
git log --oneline v2.88.247-beta..HEAD
```

Un clon por defecto entrega `main`, que **sigue** en `.247`. El objeto de esta auditoría es el **tag**, no `main` y no una rama móvil.

Diff a revisar: `v2.88.247-beta` → `v2.88.250-beta`.

Verificación offline de evidencia nueva:

```bash
python apps/api-python/scripts/dia_d_bbva_evidence_audit.py
python apps/api-python/scripts/dia_d_estudio_evidence_audit.py --package all
```

---

## 3. Diff conceptual `.247` → `.250`

El salto no es un parche de un fichero. Entre el último tag y este sello la rama acumuló, en este orden conceptual:

1. **Ola 1 AUTO (A-01…A-10).** Calendario versionado, integridad OHLCV, liquidez ADV20 PIT fail-closed, auditorías CLI, exclusión de barras futuras. Package `2.11.248-beta`: conexión de auditoría PG aislada. Package `2.11.249-beta`: cobertura de bindings, productor atómico y migración `081`.
2. **Remediación 2026-12-18.** Calendarios A-07 reales, ESLint, E2E mock, verificación Python en Docker. Listas/Estudio sin 500 por calendario ausente. Operativa manual/AUTO sobre Estudio con liquidez PIT.
3. **DÍA-D por valor.** UI `/auto/simular-valor`, modos walk-forward y contrafactual, política de estudio inline congelada, feedback durable (`082`/`083`), preflight PIT fail-closed, aislamiento de feedback del estudio.
4. **Estudios.** ACS `REFUTED` (`lags_buy_and_hold`). BBVA matriz A/B **REFUTED**. SAN habilitado con PIT oficial y **REFUTED** (`negative_net_return`). Lote BME-33: 35 listos, smokes ITX/BBVA **REFUTED**.
5. **Corrector Frontend CI.** Tests del panel diario esperan el preflight PIT.
6. **Bump** `2.11.249-beta` → `2.11.250-beta` + expediente.

Commits de evidencia SAN/BME-33: `3fe2e7c6`. Corrector CI: `c075b84b`. El SHA exacto del tag se lee con `git rev-parse v2.88.250-beta`.

---

## 4. Dictámenes económicos (hechos, no promoción)

| Valor | Hecho publicado | Dictamen |
| --- | --- | --- |
| ACS | run `d70befca33c34fd9993edd731`, neto +0,392792 % vs B&H +299,067533 % | **REFUTED** `lags_buy_and_hold` |
| BBVA matriz | 4 casos; el mejor es Modo B concentrado +22,5358 % vs B&H +320,5848 % | **REFUTED** `lags_buy_and_hold` |
| BBVA smoke legado | run `fcdf7e0d9964441496027d81d`, +1,1538 % | **REFUTED**; fuera de la matriz BBVA, dentro del lote BME-33 |
| SAN | run `20e7643b5785456fa786ce2c8`, neto −0,035984 % vs B&H +269,192458 % | **REFUTED** `negative_net_return` |
| ITX | run `063c149a12c6416eae1ea8b6b`, neto −0,643170 % vs B&H +113,941793 % | **REFUTED** `negative_net_return` |

`PASS provisional` de una matriz interna **no** equivale a ventaja frente a Buy & Hold ni a autorización de operar.

---

## 5. Gates / CI (cita)

Al abrir este acto, HEAD remoto `63c6cad6`:

- Python CI push [`51021239128`](https://github.com/jvelasca/Bolsa_V1/actions/runs/51021239128) **success**
- Frontend CI push [`51021239285`](https://github.com/jvelasca/Bolsa_V1/actions/runs/51021239285) **failure** — `estudio-daily-ops-panel.test.tsx` (2 tests: el launch del Sim Walk no esperaba preflight PIT)
- Gitleaks / Optimize lab / Fase 2 scientific de la PR: success en la última tanda observada

El corrector está en `c075b84b`. Vitest local completo tras el corrector: **427 files / 3236 tests passed**. Esa cifra es local.

El certificador de este sello es el **`Release tag CI` del tag `v2.88.250-beta`**. Hasta que ese workflow termine, no se declara CI del tag en verde.

---

## 6. Qué no certifica

- Independencia: el expediente lo escribe la parte autora.
- Reproducción del motor con la BD local.
- Que 248/249 existieran como tags.
- Fusión a `main`.
- Operativa real, AUTO, PAPER o LIVE.
- Que un umbral interno superado autorice promoción.
- El lanzador Qt y cambios locales de arranque, excluidos a propósito.

Detalle: [`evidence/v2.88.250/residual-out-of-scope.md`](./evidence/v2.88.250/residual-out-of-scope.md).

---

## 7. Prompt corto

```
Audita v2.88.250-beta (2.11.250-beta) en feat/dia-d-por-valor-simulador.
Checkout el tag, no main (main sigue en v2.88.247-beta).
Diff .247→.250:
1) Ola 1 A-01 y bumps de package 248/249 SIN tag GitHub.
2) DIA-D por valor, preflight PIT fail-closed, head Alembic 083.
3) Estudios ACS/BBVA/SAN/ITX REFUTED; 35 BME listos; 45 no-BME bloqueados.
4) Verificar manifiestos BBVA/SAN/BME-33 con los scripts offline.
5) DINERO VIRTUAL; activationAllowed=false; PR #133 OPEN; sin fusionar.
Expediente: entrega-auditoria-externa-v2.88.250-beta-2026-12-22.md
Evidence: evidence/v2.88.250/README.md
```
