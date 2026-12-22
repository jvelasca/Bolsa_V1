# Entrega para auditoría externa — `v2.88.252-beta`

> **Objeto entregado:** package `2.11.252-beta` (tag `v2.88.252-beta`) sobre
> `feat/dia-d-por-valor-simulador`. Corrector posterior al dictamen preliminar
> **NO CERTIFICABLE / NO CERRADO** de [`v2.88.251-beta`](./dictamen-preliminar-v2.88.251-beta-2026-12-22.md).
> **Ese tag histórico no se mueve:** sigue en `a824b15ec2d242a543dc0b8f14e579374b7cb9dc`.
> **Tampoco se mueve** `v2.88.250-beta` (`444760fa0457091efd12e1c09efb2605c9fb951b`).
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa publicada:** tags `v2.88.251-beta` y `v2.88.250-beta` (CI de tag rojo) y, antes,
> `v2.88.247-beta` en `main` (`04796120dc9148faea3963c9b0f295ce0d3a6d8b`).
> **Premisa:** **DINERO VIRTUAL** · `activationAllowed=false` · AUTO/PAPER **OFF**.
> Worker DÍA-D **OFF** por defecto de producto.
> **No fusiona** PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.252-beta` | `package.json` del tag |
| Tag histórico `v2.88.251-beta` inmóvil | `git rev-parse "v2.88.251-beta^{}"` = `a824b15e` |
| Tag histórico `v2.88.250-beta` inmóvil | `git rev-parse "v2.88.250-beta^{}"` = `444760fa` |
| Release tag CI de `.251` rojo | [run 51065087212](https://github.com/jvelasca/Bolsa_V1/actions/runs/51065087212) |
| Alembic head `083_dd_study_fb_uniq` | `packages/py/infrastructure/alembic/versions/083_dd_study_fb_uniq.py` |
| DINERO VIRTUAL | PROJECT_PREMISES |
| `main` intacta | `origin/main` = `04796120` |

Este documento **no** es un dictamen independiente. Es el expediente de la parte autora.

---

## 1. Índice

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.252/README.md`](./evidence/v2.88.252/README.md) | Qué sella |
| [`evidence/v2.88.252/residual-out-of-scope.md`](./evidence/v2.88.252/residual-out-of-scope.md) | Residual y exclusiones |
| [`CHANGELOG.md`](../../CHANGELOG.md) § `2.11.252-beta` | Declaración |
| [`dictamen-preliminar-v2.88.251-beta-2026-12-22.md`](./dictamen-preliminar-v2.88.251-beta-2026-12-22.md) | Dictamen de entrada `.251` |
| [`entrega-auditoria-externa-v2.88.251-beta-2026-12-22.md`](./entrega-auditoria-externa-v2.88.251-beta-2026-12-22.md) | Expediente histórico `.251` |

---

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.252-beta
git rev-parse HEAD
git rev-parse "v2.88.251-beta^{}"
git rev-parse "v2.88.250-beta^{}"
```

Un clon por defecto entrega `main`, que **sigue** en `.247`. El objeto de esta
auditoría es el **tag `.252`**, no `main` y no una rama móvil. Los tags `.250`
y `.251` permanecen como sellos históricos no certificables.

Diff a revisar: `v2.88.251-beta` → `v2.88.252-beta`.

---

## 3. Diff conceptual `.251` → `.252`

1. **Golden Day 2.0.** El fixture del proceso scheduler siembra `statementPack`
   PIT as-of. El gate `fa_pit_missing` **no** se relaja. El commit identificable
   del seed es `412f109f`.
2. **Bump** `2.11.251-beta` → `2.11.252-beta` + expediente.
3. Dictamen preliminar de `.251` archivado como expediente de entrada.

`.251` ya había cerrado Playwright mock y el lote A9/zero-human. El rojo restante
era Golden Day: el fixture sembraba sector y ADV, sin pack PIT; el proceso abría
`0 de 3` posiciones con `buy_orders=0`. En `.250` ese paso no llegó a ejecutarse.

---

## 4. Dictámenes económicos (hechos, no promoción)

Los estudios ACS/BBVA/SAN/ITX **siguen REFUTED**. Este corrector **no** reabre
el dictamen económico. Publicar `.252` no convierte un estudio refutado en
estrategia operable.

---

## 5. Gates / CI (cita)

El certificador de este sello es el **`Release tag CI` del tag `v2.88.252-beta`**.
Hasta que ese workflow termine en verde, no se declara CI del tag en verde ni
Golden Day corregido.

El CI de **rama** se espera **antes** de crear el tag. Si el Release tag CI
sale rojo, el tag nuevo **tampoco** se mueve.

Verificación local medida el 2026-12-22 sobre `412f109f` (no sustituye el CI remoto):

- Golden Day 2.0: **3 passed** in 19.13s
- Pasos dedicados posteriores de `lifecycle-pg`: productor **7**, coverage/trace **23**,
  lease/readGaps **28**, Crash/Recovery **2**, Concurrent **3**, HardKill **5**,
  crash injection **2**, multiprocess **2**

---

## 6. Qué no certifica

- Independencia: el expediente lo escribe la parte autora.
- Reproducción del motor con la BD local.
- Que `.250` o `.251` fueran certificables.
- Fusión a `main`.
- Operativa real, AUTO, PAPER o LIVE.
- Recapturas PNG `06`–`11`, el borrador BBVA, `.env` o `.venv` del lanzador.

Detalle: [`evidence/v2.88.252/residual-out-of-scope.md`](./evidence/v2.88.252/residual-out-of-scope.md).

---

## 7. Prompt corto

```
Audita v2.88.252-beta (2.11.252-beta) en feat/dia-d-por-valor-simulador.
Checkout el tag, no main (main sigue en v2.88.247-beta).
v2.88.251-beta permanece en a824b15e y no se reetiqueta.
v2.88.250-beta permanece en 444760fa y no se reetiqueta.
Diff .251→.252:
1) Golden Day 2.0 siembra statementPack PIT; fa_pit_missing no se relaja.
2) DINERO VIRTUAL; activationAllowed=false; AUTO/PAPER OFF; PR #133 OPEN.
Expediente: entrega-auditoria-externa-v2.88.252-beta-2026-12-22.md
Evidence: evidence/v2.88.252/README.md
```
