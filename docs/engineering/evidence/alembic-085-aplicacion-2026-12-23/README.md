# Aplicación controlada de Alembic 085 — 2026-12-23

Expediente de la persistencia local de `085_analysis_outcome_feed` en `bolsa_v1`.
El [dictamen recibido](./dictamen-recibido.md) se conserva sin reescribir.
El [expediente de preparación](../alembic-085-preparacion-2026-12-23/) no se reescribió.

Este ciclo detuvo consumidores, revalidó destino y backup, aplicó exclusivamente `085` y comprobó postcondiciones.
No reinició API, launcher, workers ni runner forward.
No alimentó el ledger. No abrió ADR-059.2. ADR-058 permanece congelado. AUTO/PAPER/LIVE siguen apagados.

## Constancia

| Comprobación | Resultado |
| --- | --- |
| Freeze | [`freeze-consumidores.txt`](./freeze-consumidores.txt): launcher, API, XTB mock y runner forward detenidos; Postgres en marcha |
| Destino | [`destino-revalidacion.txt`](./destino-revalidacion.txt) · [`destino-bolsa_v1.txt`](./destino-bolsa_v1.txt): `localhost:5432` / `bolsa_v1` / usuario `bolsa` / contenedor `bolsa-postgres` |
| Backup preparación | SHA-256 `83c9dbc631c64a49e512d6899fee0a8d308cf04a50d6c81ca4fd611acd5b4e5e` coincide |
| Backup post-freeze | [`copia-backup-post-freeze.txt`](./copia-backup-post-freeze.txt): SHA-256 `c3ac15178a50479cd37cd7f6d73883d1613a67051562808e1a0363ae1a9aaeee` |
| Restore scratch | [`restore-scratch.txt`](./restore-scratch.txt): `bolsa_v1_085_apply` volvió a `084`, 197 / 10, sin ledger |
| Aborto | [`aborto-api-reaparecida.txt`](./aborto-api-reaparecida.txt): otra sesión arrancó la API; bootstrap aplicó `085` y tocó 5 `updated_at` |
| Recuperación | [`restore-bolsa_v1-recuperacion.txt`](./restore-bolsa_v1-recuperacion.txt): `bolsa_v1` volvió a `084` desde la copia post-freeze, `--no-alembic` |
| Baseline fichas | [`baseline-fichas.txt`](./baseline-fichas.txt) |
| Upgrade | [`alembic-upgrade-085.txt`](./alembic-upgrade-085.txt): `084` → `085` |
| Postcondiciones | [`postcondiciones-bolsa_v1.txt`](./postcondiciones-bolsa_v1.txt) · [`alembic-current-bolsa_v1.txt`](./alembic-current-bolsa_v1.txt) |
| Aislamiento | [`post-fichas.txt`](./post-fichas.txt): las 10 fichas coinciden con el baseline |
| Ledger | 0 filas |
| Procesos al cierre | API, launcher, workers y runner forward siguen detenidos |

## Checklist

1. Consumidores congelados. Postgres no se detuvo.
2. Destino revalidado: `localhost:5432` / `bolsa_v1` / `bolsa` / `bolsa-postgres`.
3. Alembic revalidado: `current=084`, head `085`, cadena lineal.
4. Backup de preparación verificado por SHA-256. Copia post-freeze generada por `pg_dump` en streaming y restaurada en scratch.
5. Primera ventana abortada al reaparecer la API. Recuperación por restore de la copia post-freeze. Segunda ventana: `alembic upgrade 085_analysis_outcome_feed`.
6. Postcondiciones: revisión `085`, tabla, PK, unique, índice y FKs. Ledger vacío.
7. Las 10 fichas conservan identidad, publicación, outcome, news y timestamps.
8. Reinicio no autorizado en este ciclo. API y workers siguen detenidos.

## Postcondiciones del ledger

Tabla `analysis_outcome_feed` con columnas `id`, `card_id`, `instrument_id`, `timeframe`, `as_of_bar_date`, `engine_version`, `status`, `identity_key`, `resolved_bar_date`, `snapshot`, `fed_at`, `updated_at`.

- PK `analysis_outcome_feed_pkey`
- unique `analysis_outcome_feed_card_id_key`
- índice `analysis_outcome_feed_instrument_tf_asof_idx`
- FK `analysis_outcome_feed_card_id_fkey` → `instrument_technical_analyses(id)` ON DELETE CASCADE
- FK `analysis_outcome_feed_instrument_id_fkey` → `instruments(id)` ON DELETE CASCADE
- 0 filas

197 instrumentos y 10 fichas.

## Qué no se hizo

- Reiniciar API, scheduler, queue worker, launcher o runner forward
- Alimentar el ledger vivo
- Abrir ADR-059.2, formular hipótesis o cambiar parámetros
- Cambios de ADR-058
- AUTO, PAPER o LIVE
- Commit

## Siguiente

La persistencia de `085` en `bolsa_v1` queda aplicada. El reinicio de API y workers exige autorización expresa. ADR-059.2 permanece sin abrir. El bucle B sigue siendo el único camino de promoción. AUTO sigue fuera.
