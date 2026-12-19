# Inventario de calidad DÍA-D — 2026-12-19

Universo: Estudio + IBEX 35 + posiciones abiertas (**80** instrumentos).

## Reparaciones con fuente

| Qué | Causa | Resultado |
| --- | --- | --- |
| Venue `UNKNOWN` con sufijo Yahoo inequívoco | Identidad de calendario | 29 instrumentos pasaron a venue canónico (`.PA`, `.AS`, `.MI`, `.BR`, `.HE`) |
| 34 barras D1 de fin de semana en ACS | No son sesión de mercado; OHLC sintético | Retiradas |
| Backfill ACS.MC | Yahoo chart v8, `adj_close` incluido | 2045 barras `2018-12-21` → `2026-12-18` |

## Tras el gate

- **SAN** (`SAN.MC`, BME): 1317 barras `2021-10-27` → `2026-12-18`, `adj_close` completo, pasa.
- **ACS** (`ACS.MC`, BME): 2045 barras, `adj_close` completo, pasa. Un estudio de 5 años usa ese tramo certificado.
- Universo inventariado: **80/80** pasan identidad, venue, OHLC, fines de semana y `adj_close`.

## Huecos no reparables (declarados)

- Sector PIT: observaciones solo `2026-12-18` / `2026-12-19`. No se retrofecha.
- 100 instrumentos **fuera** de Estudio/IBEX/posiciones siguen con `exchange=UNKNOWN`. No entran a este inventario.
- FA as-of D exige `statementPack` ≤ D. SAN y ACS tienen pack, pero los estados anuales empiezan en `2022-12-31`. Un DÍA-D anterior declara `fa_pit_missing`, no compra, y el run queda parcial (no realimenta). No se retrofecha FA.

Migración del diario de realimentación: Alembic `082_dd_study_fb_journal`.
