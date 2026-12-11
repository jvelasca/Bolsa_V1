# Evidencia `v2.88.197-beta` — cartera AUTO virtual self-feeding (ADR-054) + remediación LAB absorbida

> **Objeto:** tag anotado `v2.88.197-beta` sobre `main`.
> **Package:** `2.11.197-beta` · **Producto:** `V2.88.197-beta`.
> **Alembic head:** `070_portfolio_auto_feedback` (migraciones aditivas `069`, `070`).
> **Premisa:** operativa **100 % virtual / PAPER**; workers AUTO **OFF** por defecto; sin órdenes a broker real.

## 1. Qué publica este sello

Absorbe en un único tip auditable los sellos CHANGELOG **195 / 196 / 197** (política de cartera,
manos libres, bucle de realimentación) más la remediación LAB / verificación / dinero del ciclo
que estaba Unreleased bajo `2.11.194-beta`.

| Sello paquete | Entrega |
| --- | --- |
| `2.11.195` | `PortfolioAutoPolicy` servidor + bandas € en `RiskAllocator` + UI Config |
| `2.11.196` | Auto-adopt/rotate mandatos `system_auto` + `maxOpenPositions` en gate |
| `2.11.197` | Feedback gobernado + auditoría `portfolio_auto_feedback_events` + ADR-054 |

**Bump:** literales `meta.bump` / `_BUMP` de CLIs DÍA-D → `2.11.197-beta` (el replay congelado
`v2_87` permanece en `2.11.0-beta`).

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.197-beta
```

## 3. API aditiva (auditoría)

- `GET|PUT /api/portfolio-auto-policy`
- `GET /api/portfolio-auto-feedback`
- `POST /api/portfolio-auto-feedback/apply`
- `POST /api/portfolio-auto-feedback/auto-adopt`

## 4. Verificación medida en local (árbol del sello)

| Comprobación | Resultado |
| --- | --- |
| `test_dia_d_bump_guard` | esperado **3 passed** |
| Portfolio AUTO unit tests | **16 passed** (medido pre-tag) |
| `test_risk_engine` + portfolio AUTO | **35 passed** (medido pre-tag) |
| Integración PG apertura | **no medida aquí** (PostgreSQL local no respondía) — declarar, no fingir |
| Release tag CI | citar **POST-TAG** (§6) |

## 5. Qué NO certifica

| No certifica | Por qué |
| --- | --- |
| Rentabilidad | AUTO OFF; virtual; sin órdenes reales |
| Walker DÍA-D calendario T0→Di | Producto siguiente (`2.11.198+`); este sello no lo incluye |
| CI del tag | Se cita POST-TAG; no auto-certifica dentro del tag |

## 6. POST-TAG (fuera del objeto)

Pegar aquí el run verde de **Release tag CI** tras publicar el Release:

- Run: _PENDIENTE_
- `certify`: _PENDIENTE_

## 7. Referencias

- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md)
- CHANGELOG `[2.11.195-beta]`…`[2.11.197-beta]`
- Migraciones: `069_portfolio_auto_policy.py`, `070_portfolio_auto_feedback.py`
