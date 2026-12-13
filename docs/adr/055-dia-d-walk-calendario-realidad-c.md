# ADR-055 — Walker DÍA-D calendario T0→Di (contraste realidad C)

- **Estado:** Accepted
- **Fecha:** 2026-12-11
- **Sellos:** `2.11.198-beta` / evidence `v2.88.198`
- **Depende de:** [ADR-049](./049-adaptacion-gobernada-por-ia.md) (as-run), [ADR-054](./054-portfolio-auto-self-feeding.md),
  premisa monetaria [PROJECT_PREMISES §7](../PROJECT_PREMISES.md)

## Contexto

Existían replay DÍA-D AUTO, as-run y LAB A·B·C, pero **no** un paseo de calendario
anclado en T0 (D0, D1, …) que confrontara, día a día, lo planificado con **dos**
columnas de realidad. El propietario eligió el contraste **C** (mercado + libro AUTO),
faseado en UI: primero mercado + decisión planificada; después libro histórico vs
contrafactual.

## Decisión

1. **Walker calendario** read-only: ancla `T0`, cursor `Di`, vecinos prev/next.
   Calendario = días con barra D1 del watch (no inventa trading days).

2. **Contraste realidad C** (tres columnas en Monitor AUTO `mode=walk`):
   - **Planificado** — artefacto `dia-d-auto` del día si existe; si no,
     `available=false` + motivo (nunca ceros).
   - **Mercado** — OHLCV del día + buy&hold acumulado T0→Di del watch.
   - **Libro AUTO** — fills/P&L durables de la cuenta en la ventana vs
     contrafactual `buy_hold_from_t0` (mismo watch).

3. **Premisas operativas (inmutables en este ADR):**
   - **DINERO VIRTUAL** (PROJECT_PREMISES §7).
   - Advisory / medición: el walker **no** escribe BD, **no** encola workers,
     **no** autoriza rotaciones.
   - Workers AUTO **OFF** por defecto (igual que ADR-054).

4. **Fail-closed:** sin cuenta → vacío; sin barras/fills → hueco declarado;
   fallo PG → nota `*_failed:…`, no fingir verde.

## Consecuencias

- Módulo puro `bolsa_application.dia_d_walk`.
- API `GET /api/auto/dia-d-walk`, `GET /api/auto/dia-d-walk/step`.
- UI `DiaDWalkPanel` · pestaña «Walker DÍA-D».
- Evidence [`v2.88.198`](../engineering/evidence/v2.88.198/README.md).

## Relacionado

- Simulador DÍA-D (motor, no observacional): [ADR-056](./056-dia-d-sim-walk.md).

## No-goals

- Sustituir as-run / replay del motor.
- Órdenes a broker real.
- Auto-activar workers o `PAPER_D_EXECUTE`.
- Mutar política de cartera desde el walker.
- Implementar el bucle Sim Walk (eso es ADR-056).
