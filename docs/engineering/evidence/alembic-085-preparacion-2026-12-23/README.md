# Preparación de Alembic 085 — 2026-12-23

Expediente de preparación de la persistencia local de `085_analysis_outcome_feed`.
El [dictamen recibido](./dictamen-recibido.md) se conserva sin reescribir.
Los expedientes previos de ADR-059.1 no se reescribieron.

Este ciclo inspeccionó la base de trabajo, generó una copia recuperable y ensayó `upgrade`/`downgrade` solo en una base scratch.
No aplicó `085` en `bolsa_v1`. No arrancó ni reinició la API, el scheduler, el queue worker ni el runner forward.
No abrió ADR-059.2. ADR-058 permanece congelado. AUTO/PAPER/LIVE siguen apagados.

## Constancia

| Comprobación | Resultado |
| --- | --- |
| Destino | [`destino-identidad.txt`](./destino-identidad.txt) · [`destino-bolsa_v1.txt`](./destino-bolsa_v1.txt): `localhost:5432` / `bolsa_v1` / usuario `bolsa` / contenedor `bolsa-postgres` / entorno local |
| Alembic en `bolsa_v1` | [`alembic-current-bolsa_v1.txt`](./alembic-current-bolsa_v1.txt): `084_tech_analysis_cards` |
| Head de código | [`alembic-heads-history.txt`](./alembic-heads-history.txt): una sola head, `085_analysis_outcome_feed`, hija de `084` |
| Precondiciones | [`precondiciones-bolsa_v1.txt`](./precondiciones-bolsa_v1.txt): 197 instrumentos, 10 fichas, ledger ausente, FKs padre presentes, rol `bolsa` con `CREATE` |
| Copia | [`copia-backup.txt`](./copia-backup.txt): gzip 254554496 bytes, SHA-256 `83c9dbc631c64a49e512d6899fee0a8d308cf04a50d6c81ca4fd611acd5b4e5e` |
| Restore scratch | [`restore-scratch.txt`](./restore-scratch.txt): `bolsa_v1_085_prep` volvió a `084`, 197 / 10, sin ledger |
| Ensayo 085 | [`ensayo-scratch-085.txt`](./ensayo-scratch-085.txt): `DRY_RUN_OK` |
| `bolsa_v1` al cierre | `084_tech_analysis_cards`; `analysis_outcome_feed` ausente |
| ADR-059.2 | No abierto |

## Contraste del dictamen

El dictamen declara ADR-059.1 funcionalmente verificado, con código y replay contrastados. El [contraste previo](../dictamen-cierre-adr059-1-2026-12-23/README.md) ya inspeccionó el repositorio. Este ciclo no reabre esas pruebas.

La persistencia local, que el dictamen dejó como pendiente y no inspeccionada, queda inspeccionada aquí. `bolsa_v1` sigue en `084`. El ledger no está materializado en la base de trabajo.

Arrancar la API o los workers sigue aplicando `085` por `database_bootstrap`. `pnpm db:ensure --migrate` y varios scripts, entre ellos `v2_76_forward_market_material.py`, también llaman a `ensure_migrated()`. La API en marcha arrancó a las 14:04, antes de existir el fichero `085` (18:43), y no se reinició en este ciclo.

## Checklist

1. Destino identificado: servidor local, puerto publicado 5432, base `bolsa_v1`, PostgreSQL 16.14, contenedor `bolsa-postgres`.
2. Alembic consultado: aplicada `084`; head de código `085`; cadena lineal.
3. Precondiciones cumplidas: padres presentes, ledger ausente, unique e índices de fichas presentes, permisos suficientes.
4. Copia generada y recuperada en scratch. `scripts/db-dump.mjs` falló por `ENOBUFS` al volcar una base de 1003 MB sin `gzip` en este Windows. La copia efectiva se hizo con `pg_dump` en streaming, gzip y sidecar SHA-256, y se restauró en `bolsa_v1_085_prep`.
5. Rollback documentado y ensayado en scratch.
6. Aplicación en `bolsa_v1`: pendiente. Este ciclo no la ejecuta.
7. Postcondiciones en `bolsa_v1`: pendientes de la aplicación.

## Rollback

Camino de referencia si más adelante falla la aplicación en `bolsa_v1`: restaurar la copia verificada de este expediente.

`downgrade()` de `085` a `084` existe. Borra el índice y la tabla `analysis_outcome_feed`. Conserva las fichas de ADR-058. En scratch, el downgrade volvió a `084`, eliminó el ledger y dejó 10 fichas.

Una migración PostgreSQL no siempre permite reversión automática segura. El dump es la recuperación de referencia.

El `upgrade()` de `085` retorna si `analysis_outcome_feed` ya existe. Una aplicación posterior tiene que comprobar unique, índice y FKs, no solo la existencia de la tabla.

Ensayo en scratch, nunca en `bolsa_v1`:

- `upgrade` a `085`: tabla, PK, unique `analysis_outcome_feed_card_id_key`, índice `analysis_outcome_feed_instrument_tf_asof_idx` y FKs a `instrument_technical_analyses` e `instruments`.
- recuentos ajenos intactos: 197 instrumentos y 10 fichas.
- `downgrade` a `084`: ledger ausente, fichas intactas.
- segundo `upgrade` a `085`: mismo esquema.
- `bolsa_v1` permaneció en `084` durante todo el ensayo.
- la base scratch se eliminó al terminar.

## Qué no se hizo

- Aplicar `085` en `bolsa_v1`
- Arrancar o reiniciar API, scheduler, queue worker o runner forward
- Alimentar el ledger vivo
- Abrir ADR-059.2, formular hipótesis o cambiar parámetros
- Cambios de ADR-058
- AUTO, PAPER o LIVE

## Siguiente

La persistencia de `085` en `bolsa_v1` sigue pendiente. El siguiente hito es la aplicación controlada de esa revisión, con los puntos 6 y 7 de la checklist, sin arrancar la API ni los workers hasta superar esas comprobaciones. ADR-059.2 permanece sin abrir. El bucle B sigue siendo el único camino de promoción. AUTO sigue fuera.
