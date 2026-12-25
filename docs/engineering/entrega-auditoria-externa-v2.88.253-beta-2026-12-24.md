# Entrega para auditoría externa — `v2.88.253-beta`

> **Objeto entregado:** package `2.11.253-beta` (tag anotado `v2.88.253-beta`)
> sobre `feat/dia-d-por-valor-simulador`. Publica el cierre comunicado del plan
> incremental de medición ficha ADR-058/059 (fases 1–11).
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa:** `v2.88.252-beta` (`c85ff9a13b570d5500d2d59abe22d01a142d47f4`).
> **Tags históricos inmóviles:** `.252` sigue en `c85ff9a1`; `.251` sigue en
> `a824b15e`; `.250` sigue en `444760fa`.
> **Premisa:** **DINERO VIRTUAL** · `activationAllowed=false` · AUTO/PAPER
> **OFF**. Worker DÍA-D **OFF** por defecto de producto. **ADR-059.2 CERRADA**.
> **No fusiona** PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133).
>
> **Estado CI de tag (2026-12-25):** el
> [Release tag CI 51751527722](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527722)
> terminó en **failure** (`frontend` por timeout de 1 test y `playwright (mock
> E2E)` por 10 fallos de contrato mock/ficha; `certify` agregado en rojo). El
> tag `v2.88.253-beta` **no se mueve** (sigue en `5febe911`). El sello **no se
> declara certificado** por CI de tag; `v2.88.252-beta` sigue siendo el último
> tag con Release tag CI verde. Detalle:
> [`evidence/v2.88.253/release-tag-ci-rojo.md`](./evidence/v2.88.253/release-tag-ci-rojo.md)
> (commit posterior de rama, fuera del árbol del tag).

Este documento **no** es un dictamen independiente. Es el expediente de la parte
autora; la evidencia de cierre es la comunicada y debe contrastarse contra el
tag y el árbol.

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.253-beta` | `package.json` del tag |
| Tag anotado `v2.88.253-beta` | objeto Git del tag sobre `feat/dia-d-por-valor-simulador` |
| Tag base `v2.88.252-beta` inmóvil | `git rev-parse "v2.88.252-beta^{}"` = `c85ff9a1` |
| Tags `.251` y `.250` inmóviles | `a824b15e` y `444760fa` |
| Alembic head `086_analysis_profile_versions` | `packages/py/infrastructure/alembic/versions/` |
| Sin migraciones aplicadas sobre `bolsa_v1` en este ciclo | límite declarado en `evidence/medicion-ficha-correcciones-2026-12-24/02-cierre-plan-incremental.md` |
| DINERO VIRTUAL | `docs/PROJECT_PREMISES.md` |
| `main` intacta | `origin/main` = `04796120` / `v2.88.247-beta` |
| Inventario pre-sello con estado Git y SHA-256 | `evidence/v2.88.253/inventario-pre-sello.*` |

---

## 1. Índice

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.253/README.md`](./evidence/v2.88.253/README.md) | Qué sella y evidencia de cierre |
| [`evidence/v2.88.253/residual-out-of-scope.md`](./evidence/v2.88.253/residual-out-of-scope.md) | Residual y exclusiones |
| [`evidence/v2.88.253/inventario-pre-sello.md`](./evidence/v2.88.253/inventario-pre-sello.md) | Inventario completo pre-sello, estado Git y SHA-256 |
| [`evidence/v2.88.253/validacion-sello.md`](./evidence/v2.88.253/validacion-sello.md) | Revalidación y correcciones exigidas por el CI de rama |
| [`evidence/v2.88.253/02-cierre-hashes.post-ci-fix.sha256.txt`](./evidence/v2.88.253/02-cierre-hashes.post-ci-fix.sha256.txt) | SHA-256 del árbol sellado tras los fixes CI |
| [`evidence/medicion-ficha-correcciones-2026-12-24/02-cierre-plan-incremental.md`](./evidence/medicion-ficha-correcciones-2026-12-24/02-cierre-plan-incremental.md) | Dictamen de cierre de fases 1–11 |
| [`evidence/medicion-ficha-correcciones-2026-12-24/02-cierre-hashes.sha256.txt`](./evidence/medicion-ficha-correcciones-2026-12-24/02-cierre-hashes.sha256.txt) | SHA-256 de los ficheros centrales del plan |
| [`evidence/medicion-ficha-correcciones-2026-12-24/02-cierre-pytest.txt`](./evidence/medicion-ficha-correcciones-2026-12-24/02-cierre-pytest.txt) | Comandos y resultados de la batería |
| [`puerta-adr059-2-aprendizaje-2026-12-24.md`](./puerta-adr059-2-aprendizaje-2026-12-24.md) | Puerta ADR-059.2 **CERRADA** |
| [`backlog-versionado-pack-adr058-2026-12-24.md`](./backlog-versionado-pack-adr058-2026-12-24.md) | Backlog RSI, ZigZag y pivots (no ejecutado) |
| [`release-notes-v2.88.253-beta.md`](./release-notes-v2.88.253-beta.md) | Notas de release del sello |
| [`CHANGELOG.md`](../../CHANGELOG.md) § `2.11.253-beta` | Declaración |
| [`adr/058-ficha-analisis-tecnico.md`](../adr/058-ficha-analisis-tecnico.md) | Contrato de medición |
| [`adr/059-autoaprendizaje-gobernado-ficha.md`](../adr/059-autoaprendizaje-gobernado-ficha.md) | Gobernanza del aprendizaje |

---

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.253-beta
git rev-parse HEAD
git rev-parse "v2.88.252-beta^{}"
git rev-parse "v2.88.251-beta^{}"
git rev-parse "v2.88.250-beta^{}"
```

Un clon por defecto entrega `main`, que **sigue** en `.247`. El objeto de esta
auditoría es el **tag `v2.88.253-beta`**, no `main` y no una rama móvil.

Diff a revisar: `v2.88.252-beta` → `v2.88.253-beta`.

---

## 3. Qué publica este sello

1. **Calendario, venue y ventanas.** Sesiones de manifiesto para `1d`, semanas
   ISO para `1wk`, fallback declarado; `threshold_first` con `1h` cuenta como
   cierre adverso, marca `threshold_pierced`, encadena racha e invalida con dos
   cierres adversos.
2. **Regresión de medición.** 5 sondas reproducibles `ok: true` en
   `scripts/verify/verify_technical_analysis_measurement.py`.
3. **Scorecard versionado.** Por motor, perfil, activo, timeframe y periodo;
   `-1R` adverso de fichas inconclusas informado aparte.
4. **Perfil inmutable con ACK y rollback.** Migración
   `086_analysis_profile_versions` (no aplicada sobre `bolsa_v1` en este ciclo);
   versión hija con hash, rollback multinivel sin borrar historial y vetos que
   no tocan el perfil.
5. **Integración diagnóstico-simulador.** Replay alineado al offset de 60
   barras cerradas, episodios no solapados e `integrationsAutomatically=false`.
6. **Noticias.** Proxy gobernado o inyectado, contrato `NewsChannelV1`
   validado, payload inválido `inconclusive` con hueco declarado y fallback
   heurístico declarado; no altera porcentajes ni publicación congelada.
7. **Backlog versionado del pack.** BK-PACK-01 (RSI en serie plana), BK-PACK-02
   (confirmación ZigZag) y BK-PACK-03 (OHLC/sesión/`availableAt` de pivots):
   documentado, **no ejecutado**; pack v2, goldens v2, umbrales y modos
   intactos.
8. **Puerta ADR-059.2 cerrada.** Requisitos de entrada, alcance y prohibiciones
   declarados; no se inicia optimización ni hipótesis.

### Evidencia comunicada de cierre

- Focalizado: **115 passed in 7.55s**.
- Aplicación: **4071 passed, 5 skipped in 250.30s**.
- Sondas: **5/5 `ok: true`**.
- Web: `typecheck` exit 0; `lint` exit 0; tarjeta **4 passed**.
- `02-cierre-hashes.sha256.txt`: **0 discrepancias** en el commit de cierre
  `53fe1370`. Tras los fixes CI, el árbol sellado se verifica con
  [`evidence/v2.88.253/02-cierre-hashes.post-ci-fix.sha256.txt`](./evidence/v2.88.253/02-cierre-hashes.post-ci-fix.sha256.txt):
  **0 discrepancias**.
- Revalidación en el árbol del sello: **115 passed in 7.93s**, **4071 passed,
  5 skipped in 207.31s**, **5/5 sondas `ok: true`**, web `typecheck`/`lint`
  exit 0 y tarjeta **4 passed**.
- Primer CI de rama: `Python CI`
  ([51545752119](https://github.com/jvelasca/Bolsa_V1/actions/runs/51545752119))
  y `Frontend CI`
  ([51545752130](https://github.com/jvelasca/Bolsa_V1/actions/runs/51545752130))
  en rojo por Ruff `I001` (10 ficheros), guardias de head Alembic en `085`,
  contrato OpenAPI sin regenerar y, al reejecutar la suite web, el ratchet
  `format-ratchet.test.ts` (131 > 130 por 7 `.toFixed(2)` en la ficha).
  Correcciones en commit posterior: Ruff **0**, `lint-imports` **4/4**, `mypy`
  **679 ficheros sin issues**, focalizado + guarda Alembic **117 passed**
  (**115 passed** en la batería focalizada final), `contract:check` OK, ficha
  migrada a `formatNumberWith` de `@/lib/format` (total **124 <= 130**),
  `typecheck`/`lint` verdes y suite web completa **427 archivos / 3240 tests
  passed**. Detalle:
  [`evidence/v2.88.253/validacion-sello.md`](./evidence/v2.88.253/validacion-sello.md).

### Las dos observaciones del dictamen anterior

1. **SHA y cambios sin commit.** El inventario pre-sello
   (`evidence/v2.88.253/inventario-pre-sello.md`) conserva las **380 entradas**
   de `git status --porcelain=v1 -uall` previas al bump y al expediente
   (61 `M`, 319 `??`), con estado Git, SHA-256 por fichero y clasificación entre
   incluidos y excluidos. Los 12 PNG recapturados se restauraron a los bytes de
   `v2.88.252-beta` y el borrador BBVA queda fuera del commit.
2. **Puerta ADR-059.2.** Sigue **CERRADA**. El último corte de arranque
   declarado registró `closedOperable=0` y muestra insuficiente; sin
   autorización expresa no se abre. No se afirma que el simulador descubra
   mejoras generalizables.

---

## 4. Qué no debe darse todavía por cumplido

| Objetivo | Situación |
| --- | --- |
| Medición ADR-058 | Plan de correcciones cerrado según evidencia comunicada |
| Alimentación y diagnóstico ADR-059.1 | Funcionamiento acreditado previamente |
| Infraestructura de aprendizaje | Ampliada y gobernada |
| Aprendizaje generalizable | **No demostrado todavía** |
| Mejora progresiva de la tasa de éxito | **No demostrada todavía** |
| Optimización por activo y régimen | **No acreditada** por el cierre del plan |
| ADR-059.2 | **Cerrada**, correctamente |
| RSI, ZigZag y pivots | Backlog versionado; **no resueltos** |

---

## 5. Dictámenes económicos (hechos, no promoción)

Los estudios ACS, BBVA, SAN e ITX **siguen REFUTED**. Este sello no reabre ese
dictamen ni demuestra rentabilidad.

---

## 6. Gates / CI (cita)

El certificador de este sello es el **`Release tag CI` del tag
`v2.88.253-beta`**. El CI de rama se espera antes de crear el tag. Si el Release
tag CI sale rojo, el tag nuevo **no se mueve** y se documenta el run.

**Resultado observado:** el CI de rama en `5febe911` terminó en verde (push
Python CI [51657843190](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843190),
Frontend CI [51657843216](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843216),
Optimize lab [51657843219](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843219),
Fase 2 [51657843191](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843191),
y PR equivalentes en verde). El **Release tag CI**
[51751527722](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527722)
terminó en **failure**:

- `frontend`: `Test web` con 1 timeout de 5000 ms en
  `dia-d-auto-run.test.tsx:119` (`1 failed | 3239 passed`); el mismo SHA pasó
  Frontend CI en rama y en el push del tag.
- `playwright (mock E2E)`: 10 failed, 1 flaky, 87 skipped, 177 passed. Los
  mocks genéricos responden `{ data: [] }` a la ruta nueva
  `/api/instruments/:id/technical-analysis`; `TechnicalAnalysisCard` no valida
  la forma y accede a `publication.direction`, rompiendo el render mock de
  Mercado/DECISIÓN. Es una regresión de contrato mock/ficha que solo ejerce el
  Release tag CI.
- `certify`: failure agregado por los jobs anteriores.
- Adicionalmente, el push del tag `Python CI`
  ([51751527682](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527682))
  falló `Pytest` por 1 test aislado (`1 failed, 7999 passed, 104 skipped`) en
  `test_index_membership_join_leave.py`, que pasó en rama.

El tag anotado `v2.88.253-beta` permanece inmóvil en `5febe911`. El sello **no
se declara certificado** por CI de tag; cualquier corrección requiere un sello
posterior. Detalle:
[`evidence/v2.88.253/release-tag-ci-rojo.md`](./evidence/v2.88.253/release-tag-ci-rojo.md)
(commit posterior de la rama; no está dentro del tag).

Verificación local comunicada el 2026-12-24 sobre el árbol sellado (no sustituye
el CI remoto):

- Focalizado: **115 passed**
- Suite de aplicación: **4071 passed, 5 skipped**
- Sondas: **5/5 `ok: true`**
- Web typecheck/lint: exit 0; test de tarjeta: **4 passed**; suite completa
  **427 archivos / 3240 tests passed**; ratchet `format-ratchet.test.ts`
  **124 <= 130**

---

## 7. Qué no certifica

- Independencia: el expediente lo escribe la parte autora.
- Aprendizaje generalizable ni mejora progresiva de la tasa.
- Reproducción del motor con la BD local.
- Aplicación de migraciones `084`–`086` sobre `bolsa_v1` en este ciclo.
- Fusión a `main`, operativa real, AUTO, PAPER o LIVE.
- Recapturas PNG excluidas, borrador BBVA, `.env` o `.venv` del lanzador.
- Que `.250` o `.251` fueran certificables.

Detalle: [`evidence/v2.88.253/residual-out-of-scope.md`](./evidence/v2.88.253/residual-out-of-scope.md).

---

## 8. Prompt corto

```
Audita v2.88.253-beta (2.11.253-beta) en feat/dia-d-por-valor-simulador.
Checkout el tag, no main (main sigue en v2.88.247-beta).
v2.88.252-beta permanece en c85ff9a1 y no se reetiqueta.
v2.88.251-beta permanece en a824b15e; v2.88.250-beta permanece en 444760fa.
Diff .252->.253:
1) Cierre fases 1-11 ADR-058/059: calendario/venue, threshold_first 1h,
   scorecard versionado, -1R adverso separado, perfil inmutable 086 con
   ACK/rollback, integracion diagnostico-simulador, noticias contractuales,
   backlog RSI/ZigZag/pivots no ejecutado, puerta ADR-059.2 CERRADA.
2) Evidencia comunicada: 115 focalizados, 4071 aplicacion (5 skipped),
   5/5 sondas, web 4/4 tarjeta.
3) Inventario pre-sello con 380 entradas, estado Git y SHA-256.
4) DINERO VIRTUAL; activationAllowed=false; AUTO/PAPER OFF; PR #133 OPEN.
Expediente: entrega-auditoria-externa-v2.88.253-beta-2026-12-24.md
Evidence: evidence/v2.88.253/README.md
```
