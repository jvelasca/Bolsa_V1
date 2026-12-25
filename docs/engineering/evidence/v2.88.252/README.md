# Evidence pack — `v2.88.252-beta` / package `2.11.252-beta`

**Fecha:** 2026-12-22  
**Ámbito:** sello corrector posterior al dictamen preliminar **NO CERTIFICABLE / NO CERRADO** de
[`v2.88.251-beta`](../v2.88.251/README.md). Ese tag **no se mueve**.  
**Rama:** `feat/dia-d-por-valor-simulador`. **`main` no se mueve.** PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece OPEN.

## Qué sella

1. **Custodia de `.251` y `.250`.** Tag anotado `v2.88.251-beta` → `a824b15ec2d242a543dc0b8f14e579374b7cb9dc`. Release tag CI [`51065087212`](https://github.com/jvelasca/Bolsa_V1/actions/runs/51065087212) rojo en `lifecycle-pg` (Golden Day 2.0) y `certify`. Playwright mock **success**. Tag `v2.88.250-beta` sigue en `444760fa0457091efd12e1c09efb2605c9fb951b`.
2. **Golden Day 2.0.** El fixture `_seed_instrument` de `test_golden_day_v2_process_pg.py` siembra `healthy_statement_pack()` as-of. Sin pack el BUY se veta por `fa_pit_missing`. Sembrar el pack **no** relaja el gate.
3. **Helpers reutilizados.** Crash/Recovery, Concurrent, Multiprocess, DÍA-D trace, identity battery y ESTUDIO chain importan el mismo `_seed_instrument`.

## Evidencia local (2026-12-22)

Medida sobre commit `412f109f` y BD scratch `bolsa_v1_golden_diag`. No sustituye el Release tag CI.

| Comprobación | Resultado local |
| --- | --- |
| Golden Day 2.0 (`AUTO_GOLDEN_DAY_V2_PG_REQUIRED=1`) | 3 passed in 19.13s |
| Ruta REAL del productor | 7 passed |
| Coverage / DÍA-D trace / watch / PAPER / chain / identity / attempt cap | 23 passed |
| Lease / readGaps / savepoint | 28 passed |
| Crash/Recovery | 2 passed |
| Concurrent AUTO | 3 passed |
| HardKill recovery | 5 passed |
| Crash injection | 2 passed |
| Multiprocess AUTO | 2 passed |
| `ruff` del fixture Golden Day | All checks passed |

El certificador remoto es el CI del tag `.252`. Hasta que ese workflow termine en verde, Golden Day **no** se declara corregido.

## Fuera de alcance

Ver [`residual-out-of-scope.md`](residual-out-of-scope.md).

## Invariantes

- **DINERO VIRTUAL.** `activationAllowed=false`. Workers AUTO/PAPER **OFF**.
- Worker DÍA-D **OFF** por defecto de producto.
- Sin órdenes reales. Sin promoción de estrategias.
- PR #133 no fusionada. `main` = `04796120` / `v2.88.247-beta`.
- Tags `.250` y `.251` inmóviles.

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.252-beta-2026-12-22.md)
- [Dictamen `.251`](../../dictamen-preliminar-v2.88.251-beta-2026-12-22.md)
- [Dictamen `.250`](../../dictamen-preliminar-v2.88.250-beta-2026-12-22.md)
- Padre histórico [`v2.88.251`](../v2.88.251/README.md)
